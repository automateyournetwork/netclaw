import {test} from 'node:test';
import assert from 'node:assert/strict';
import {reviewDetails, submitDecision, executeApproved, executionStatus} from './access-review.js';

const row = {review_id:'review-1',revision:1,digest:'f'.repeat(64),requester:'author',action:'execute',
  targets:['asset/device-1'],summary:'interface / set-description',change_ref:'CHG1',expires_ms:200,state:'pending',confirmation:'fresh-private-value'};

for (const kind of ['approved','self','revoked','edited','expired','replayed','uncertain']) {
  test('Frozen named review '+kind,async () => {
    const reviewed = reviewDetails(row,row.review_id), requests=[], marks=[];
    assert.equal('confirmation' in reviewed,false);
    const call=async body=>{
      requests.push(body);
      if(body.action==='capabilities') return {schema:1,actions:kind==='revoked'?[]:['decide']};
      if(body.action==='review') return {...row,revision:kind==='edited'?2:1};
      if(kind==='uncertain') throw Error('No reply');
      return {state:'approved'};
    };
    const attempt=()=>submitDecision({subject:kind==='self'?'author':'reviewer',call,reviewed,decision:'approve',now:()=>kind==='expired'?200:100,
      markSent:(id,rev)=>{if(kind==='replayed'||marks.length) throw Error('Already sent'); marks.push([id,rev]);}});
    if(kind==='approved') {
      assert.deepEqual(await attempt(),{state:'approved'});assert.deepEqual(marks,[['review-1',1]]);
      assert.equal(requests.at(-1).confirmation,row.confirmation);
    } else {
      await assert.rejects(attempt);if(kind==='uncertain') await assert.rejects(attempt);
    }
    assert.equal(requests.filter(r=>r.action==='decide').length,['approved','uncertain'].includes(kind)?1:0);
  });
}

test('capability negotiation and read-only peer and knowledge projections', async () => {
  const {availableActions,peerEligibility,knowledgeMatches} = await import('./access-review.js');
  assert.deepEqual(availableActions({schema:1,actions:['peer_check','knowledge_search','future_action']}),['peer_check','knowledge_search']);
  // Spec 209 FR-031: a root manager can confirm a delegated grant from the review queue.
  assert.deepEqual(availableActions({schema:1,actions:['policy_read','policy_confirm']}),['policy_read','policy_confirm']);
  const response={phase:'preflight',eligible:true,peer_cluster_id:'peer',member_id:'member',tool:'subnet_calculator',expires_ms:1000,
    assertion_sha256:'a'.repeat(64),member_sha256:'b'.repeat(64),tool_sha256:'c'.repeat(64)};
  assert.equal(peerEligibility(response,'peer','member').summary,'Permission check passed. No tool was started.');
  assert.throws(()=>peerEligibility(response,'other','member'));
  const document={id:'doc',title:'Readme',doc_type:'text',page_count:1};
  assert.deepEqual(knowledgeMatches({collection:'knowledge:test',documents:[{...document,body:'private'}]},'knowledge:test',10),[document]);
  const unpaged = {...document,page_count:null};
  assert.deepEqual(knowledgeMatches({collection:'knowledge:test',documents:[unpaged]},'knowledge:test',10),[unpaged]);
  assert.throws(()=>knowledgeMatches({collection:'knowledge:other',documents:[document]},'knowledge:test',10));
});

test('approved execution rereads exact state and fences an uncertain send',async()=>{
  const approved=reviewDetails({...row,state:'approved'},row.review_id);
  let sent=false, submits=0;
  const attempt=(subject,latest=approved)=>executeApproved({subject,reviewed:approved,now:()=>100,
    call:async req=>{
      if(req.action==='capabilities') return {schema:1,actions:['execute']};
      if(req.action==='status') return latest;
      assert.deepEqual(req,{action:'execute',review_id:row.review_id,digest:row.digest,revision:row.revision});
      assert.equal(sent,true);submits++;throw Error('Reply lost.');
    },
    markSent:()=>{if(sent) throw Error('Check original execution.');sent=true;}
  });
  await assert.rejects(()=>attempt('reviewer'));
  await assert.rejects(()=>attempt('author',{...approved,summary:'Changed'}));
  assert.equal(sent,false);
  await assert.rejects(()=>attempt('author'));
  await assert.rejects(()=>attempt('author'));
  assert.equal(submits,1);
  assert.deepEqual(executionStatus({review_id:row.review_id,state:'unknown',raw:'secret'},row.review_id),{review_id:row.review_id,state:'unknown'});
  assert.throws(()=>executionStatus({review_id:row.review_id,state:'verified_success'},'other-id'));
});
