import test from 'node:test';
import assert from 'node:assert/strict';
import {build} from 'esbuild';

const bundle=await build({entryPoints:['src/views/accounts.ts'],bundle:true,write:false,platform:'node',format:'cjs',external:['vscode']});
const target={name:'sam',subject:'subject-sam',display_name:'Sam',disabled:false,admin:true};
function native({picks,inputs,confirm=true,operator=false,sso=false}) {
  const writes=[], warnings=[], prompts=[];
  const client={ssoAvailable:sso,base:'https://border.example.test',accountAccess:true,sessionState:{principal:{subject:target.subject,display_name:'Sam',roles:[operator?'operator':'owner']}},
    async listAccounts(){assert.equal(operator,false);return [target];},async changeAccount(...args){writes.push(args);}};
  const window={
    async showQuickPick(items){const wanted=picks.shift();return items.find(i=>(i.label??i)===wanted);},
    async showInputBox(options){prompts.push(options);return inputs.shift();},
    async showWarningMessage(message,options,label){warnings.push({message,options,label});return confirm?label:undefined;},
    async showInformationMessage(){},
  };
  const module={exports:{}};
  new Function('require','module','exports',bundle.outputFiles[0].text)(()=>({window}),module,module.exports);
  return {run:()=>module.exports.manageBorderAccounts(client,()=>{}),writes,warnings,prompts};
}
test('native account form confirms role grants and keeps credentials out of its review', async()=>{
  const f=native({picks:['Add account','Administrator'],inputs:['jo','Jo','example-new-password']});await f.run();
  assert.equal(f.prompts.at(-1).password,true);assert.equal(f.warnings[0].options.modal,true);
  assert.match(f.warnings[0].options.detail,/Administrator/);assert.doesNotMatch(JSON.stringify(f.warnings),/example-new-password/);
  assert.deepEqual(f.writes[0][1],{action:'add',name:'jo',display:'Jo',admin:true,password:'example-new-password'});
});
test('native self-demotion requires current credential and cancel emits no mutation',async()=>{
  const f=native({picks:['sam','Edit account','Operator'],inputs:['Sam','example-current-password'],confirm:false});
  await f.run();assert.equal(f.prompts.at(-1).password,true);assert.equal(f.writes.length,0);
  const self=native({picks:[],inputs:['old-example','example-changed-password'],operator:true});await self.run();
  assert.equal(self.prompts.every(p=>p.password),true);assert.deepEqual(self.writes[0][1],{action:'change-password',current_password:'old-example',password:'example-changed-password'});
});
test('native explicit linking reviews the issuer and immutable subject and cancellation leaves the account untouched',async()=>{
  const args={picks:['sam','Link external identity'],inputs:['https://identity.example.test','external-0123'],sso:true};
  const f=native(structuredClone(args));await f.run();
  assert.deepEqual(f.writes[0][1],{action:'link',name:'sam',issuer:args.inputs[0],subject:args.inputs[1]});
  assert.match(f.warnings[0].options.detail,/external-0123/);
  const cancelled=native({...structuredClone(args),confirm:false});await cancelled.run();assert.equal(cancelled.writes.length,0);
});
