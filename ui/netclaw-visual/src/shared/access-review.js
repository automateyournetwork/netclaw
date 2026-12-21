const id = value => typeof value === 'string' && /^[A-Za-z0-9_.:-]{1,200}$/.test(value);
const actions = new Set(['baseline','inbox','review','decide','status','audit','prepare','prepare_status','policy_read','policy_replace','policy_confirm','diagnose','diagnose_status','peer_check','knowledge_search','reachability','device_diagnose','device_status','execute','execute_status','capabilities']);

export function availableActions(value) {
  if (value?.schema !== 1 || !Array.isArray(value.actions) || value.actions.length > 64 ||
      value.actions.some(action => typeof action !== 'string')) throw Error('Invalid Border capabilities.');
  return value.actions.filter(action => actions.has(action));
}

export function reviewerInbox(value) {
  if (!Array.isArray(value?.reviews) || value.reviews.length > 256 ||
      value.reviews.some(row => !id(row?.review_id) || !Number.isSafeInteger(row.revision) || row.revision < 0)) throw Error('Invalid Border review list.');
  return value.reviews.map(({review_id, revision}) => ({review_id, revision}));
}

/** Only these fields may be shown to the reviewer. Confirmation stays in memory. */
export function reviewDetails(row, expected) {
  if (!id(expected) || row?.review_id !== expected || !Number.isSafeInteger(row.revision) ||
      row.revision < 0 || !/^[a-f0-9]{64}$/.test(row.digest) || !id(row.requester) ||
      !id(row.action) || !Array.isArray(row.targets) || !row.targets.length || row.targets.length > 128 ||
      row.targets.some(target => typeof target !== 'string' || !target || target.length > 255) ||
      typeof row.summary !== 'string' || row.summary.length > 8192 || !Number.isSafeInteger(row.expires_ms) ||
      typeof row.state !== 'string' || !(row.change_ref == null || typeof row.change_ref === 'string'))
    throw Error('Invalid Border review.');
  const { review_id, revision, digest, requester, action, targets, summary, change_ref, expires_ms, state } = row;
  return { review_id, revision, digest, requester, action, targets, summary, change_ref, expires_ms, state };
}

export async function submitDecision({call, subject, reviewed, decision, markSent, now = Date.now}) {
  if (!['approve','reject'].includes(decision) || reviewed.requester === subject) throw Error('Independent approval required.');
  if (!availableActions(await call({action:'capabilities'})).includes('decide')) throw Error('Review permission changed.');
  const fresh = await call({action:'review',review_id:reviewed.review_id});
  if (JSON.stringify(reviewDetails(fresh, reviewed.review_id)) !== JSON.stringify(reviewed) || fresh.state !== 'pending' ||
      fresh.expires_ms <= now() || typeof fresh.confirmation !== 'string' || !fresh.confirmation || fresh.confirmation.length > 2048)
    throw Error('This review changed or expired. Read the current review before deciding.');
  await markSent(fresh.review_id, fresh.revision);
  return call({action:'decide', review_id:fresh.review_id, revision:fresh.revision, digest:fresh.digest,
    confirmation:fresh.confirmation, decision});
}

export function peerEligibility(result, peer, member) {
  if (result?.phase !== 'preflight' || result.eligible !== true || result.peer_cluster_id !== peer ||
      result.member_id !== member || result.tool !== 'subnet_calculator' || !Number.isSafeInteger(result.expires_ms) ||
      !['assertion_sha256','member_sha256','tool_sha256'].every(key => /^[a-f0-9]{64}$/.test(result[key])))
    throw Error('Invalid peer permission check.');
  return {summary:'Permission check passed. No tool was started.', peer:result.peer_cluster_id, member:result.member_id,
    tool:result.tool, expires_ms:result.expires_ms, assertion_sha256:result.assertion_sha256};
}

export function knowledgeMatches(page, collection, limit) {
  if (page?.collection !== collection || !Array.isArray(page.documents) || page.documents.length > limit)
    throw Error('Invalid knowledge search results.');
  return page.documents.map(row => {
    if (!row || !['string','number'].includes(typeof row.id) || typeof row.title !== 'string' ||
        typeof row.doc_type !== 'string' || (row.page_count !== null && (!Number.isSafeInteger(row.page_count) || row.page_count < 0 || row.page_count > 1_000_000)))
      throw Error('Invalid knowledge document.');
    const {id,title,doc_type,page_count} = row;
    return {id,title,doc_type,page_count};
  });
}

export function executionStatus(value, expected) {
  const states = ['dispatch_pending','refused','unknown','verified_failure','verified_success'];
  if (!id(expected) || value?.review_id !== expected || !states.includes(value.state) ||
      (value.evidence_sha256 != null && !/^[a-f0-9]{64}$/.test(value.evidence_sha256)))
    throw Error('Invalid original execution status.');
  const {review_id,state,evidence_sha256} = value;
  return {review_id,state,...(evidence_sha256 ? {evidence_sha256} : {})};
}

export async function executeApproved({call, reviewed, subject, markSent, now = Date.now}) {
  if (subject !== reviewed.requester || reviewed.state !== 'approved' || reviewed.action !== 'execute' ||
      !availableActions(await call({action:'capabilities'})).includes('execute')) throw Error('Execution permission changed.');
  const id = reviewed.review_id;
  const fresh = reviewDetails(await call({action:'status',review_id:id}), id);
  if (JSON.stringify(fresh) !== JSON.stringify(reviewed) || fresh.expires_ms <= now())
    throw Error('The approved review changed or expired.');
  await markSent(id);
  return executionStatus(await call({action:'execute',review_id:id,revision:fresh.revision,digest:fresh.digest}),id);
}
