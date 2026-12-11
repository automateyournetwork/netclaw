#!/usr/bin/env node
import { managementDiscovery } from '../ui/netclaw-visual/src/hud-server/management.js';
import { resolveTarget } from './lib/claw-files.mjs';
import { registerOwned, startOwned, definition, ownedState } from './lib/claw-process.mjs';
import fs from 'node:fs';
import os from 'node:os';
import { supportsHudNode } from './hud-node-version.mjs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { requireHumanEntry } from './lib/human-entry.mjs';
import { spawn } from 'node:child_process';
import { randomBytes } from 'node:crypto';
import net from 'node:net';
import { resolveRuntime, selectRuntime, readPrivate, writePrivate } from './runtime-selection.mjs';
import { parseEnvData } from '../ui/netclaw-visual/src/security/private-files.js';
import { hudPorts, hudHost } from '../ui/netclaw-visual/src/security/local-access.js';
import { ensureLocalAccess, readLocalAccess, openUrl } from '../ui/netclaw-visual/src/security/local-auth.js';
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..');
const args=process.argv.slice(2), env={...process.env};
for (const [flag,key] of [['--runtime','NETCLAW_RUNTIME'],['--home','HUD_HOME']]) {
  const index=args.indexOf(flag); if(index>=0) { if(!args[index+1]) throw Error(flag+' requires a value'); env[key]=args[index+1]; args.splice(index,2); }
}
if(env.HUD_HOME) {
  if(!env.NETCLAW_RUNTIME) throw Error('--home requires --runtime openclaw or --runtime hermes');
  env[env.NETCLAW_RUNTIME==='hermes'?'HERMES_HOME':'OPENCLAW_STATE_DIR']=env.HUD_HOME;
}
const children=[];
const stop=()=>{ for(const child of children) { try { process.kill(-child.pid,'SIGTERM'); } catch { child.kill(); } } };
process.once('SIGINT',stop); process.once('SIGTERM',stop);
try {
  const mode=args[0] || 'start';
  if (mode==='open') {
    // Spec 209 FR-004: mint a single-use, 120-second sign-in link for the
    // running local HUD from its private key. The key never leaves this host.
    const selected=resolveRuntime({env});
    if(!selected.installationId) throw Error('Start the HUD once before opening it: netclaw hud');
    let key;
    try { key=readLocalAccess(selected.home,selected.installationId); }
    catch(error) { throw Error(error.code==='ENOENT'?'Start the HUD first: netclaw hud':'The HUD access key is unsafe. Fix its permissions (0600, owned by you) or remove it and restart the HUD.'); }
    const url=openUrl(`http://localhost:${hudPorts(env).ui}`,key,selected.installationId);
    if(args.includes('--print')) console.log(url);
    else {
      const [command,argv]=process.platform==='darwin'?['open',[url]]:process.platform==='win32'?['cmd',['/c','start','""',url]]:['xdg-open',[url]];
      const child=spawn(command,argv,{stdio:'ignore',detached:true}); child.on('error',()=>console.log(url)); child.unref();
      console.log('Opened a one-time HUD sign-in link (valid for 2 minutes).');
    }
  } else if (mode==='select') {
    const selected=selectRuntime(args[1] || env.NETCLAW_RUNTIME,args[2] || env.HUD_HOME,env);
    console.log(`Selected ${selected.kind}: ${selected.home}`);
  } else {
    let selected=resolveRuntime({env});
    if (['start','managed'].includes(mode) && !args.includes('--dry-run')) {
      requireHumanEntry(selected.home, env);
      if (mode==='start' && !selected.installationId) selected=resolveRuntime({env,initialize:true});
    }
    if(!['start','managed','status','--dry-run'].includes(mode)) throw Error('Usage: netclaw hud [start|managed|status|open [--print]|select KIND HOME] [--runtime KIND --home PATH] [--dry-run]');
    if(mode==='status' || args.includes('--dry-run')) {
      let readiness={ready:false,code:'runtime_stopped',executionVerified:false};
      if(selected.kind==='hermes' && mode==='status') {
        try {
          const auth=readPrivate(path.join(selected.statePath,'companion-auth.json'));
          const response=await fetch(`http://127.0.0.1:${auth.port || 8643}/health/detailed`,{headers:{Authorization:'Bearer '+auth.key},signal:AbortSignal.timeout(1500)});
          const status=await response.json();
          if(response.ok && status.installationId===selected.installationId)readiness=status;
        } catch {} // Observation only: no spawn, key generation or credential prompt.
      }
      console.log(JSON.stringify({...selected,configurationPresent:fs.existsSync(selected.configPath),legacyRepositoryEnvFallback:selected.kind==='openclaw' && fs.existsSync(path.join(root,'.env')),migrationGuidance:selected.kind==='openclaw'?'Repository .env fallback is retained. Use scripts/import-env.py explicitly to consolidate selected-home values.':undefined,readiness},null,2));
    }
    else {
      if(!supportsHudNode()) throw Error('HUD requires Node 24.19+ (qualified runtime).');
      if(!fs.existsSync(selected.configPath)) throw Error(`Run ${selected.kind} setup for the selected home before launching the HUD.`);
      const ui=path.join(root,'ui/netclaw-visual');
      // Parse only the selected home's literal dotenv. Explicit process values win.
      const configured=fs.existsSync(selected.envPath)?parseEnvData(fs.readFileSync(selected.envPath,'utf8')):{};
      const explicit=new Set(Object.keys(env));
      Object.assign(env,{...configured,...env}, {NETCLAW_RUNTIME:selected.kind,NETCLAW_HUD_INSTALLATION_ID:selected.installationId});
      if(selected.kind==='hermes') { for(const key of Object.keys(env)) if(key.startsWith('OPENCLAW_')) delete env[key]; env.HERMES_HOME=selected.home; }
      else Object.assign(env,{OPENCLAW_HOME:env.OPENCLAW_HOME || env.HOME || os.homedir(),OPENCLAW_STATE_DIR:selected.home,OPENCLAW_CONFIG_PATH:selected.configPath});
      if(mode==='managed') {
        if(selected.kind==='hermes')readPrivate(path.join(selected.statePath,'companion-auth.json'));
        const target=await resolveTarget(await managementDiscovery(selected,root,env.HUD_AGENT_ID,env));
        const existing=definition(target,'hud');
        if(existing && (await ownedState(target,existing)).state!=='stopped')throw Error('This HUD already has an active owner.');
        // Spec 211 F-070: the ownership record never copies the selected home's .env (API keys). The owned child is
        // this launcher in `start` mode, which re-reads that .env itself; only explicit process values are recorded.
        const ownedEnv=Object.fromEntries(Object.entries(env).filter(([key])=>explicit.has(key) || !Object.hasOwn(configured,key)));
        const descriptor=registerOwned(target,'hud',process.execPath,[path.join(root,'scripts/hud-launch.mjs'),'start','--runtime',selected.kind,'--home',selected.home],ownedEnv,root,{url:`http://127.0.0.1:${hudPorts(env).api}/api/runtime`,httpUrls:[`http://127.0.0.1:${hudPorts(env).ui}/`],installationId:selected.installationId,kind:selected.kind});
        await startOwned(target,descriptor);
        console.log('Managed HUD ready. Its private ownership record supports offline VS Code controls.');
        process.exit(0);
      }
      const ports=hudPorts(env), companionPort=Number(env.NETCLAW_HERMES_HUD_PORT || 8643);
      if(selected.kind==='hermes' && (!Number.isInteger(companionPort)||companionPort<1024||companionPort>65535||Object.values(ports).includes(companionPort))) throw Error('Invalid or conflicting companion port.');
      const endpoints=[['HUD API','127.0.0.1',ports.api],['HUD UI',hudHost(env),ports.ui]];
      if(selected.kind==='hermes')endpoints.push(['Hermes companion','127.0.0.1',companionPort]);
      // Probe before creating credentials or starting children. The actual bind
      // still rejects a race; never attach to or stop an unrelated listener.
      for(const [label,host,port] of endpoints)await new Promise((resolve,reject)=>{
        const probe=net.createServer();
        probe.once('error',()=>reject(Error(`${label} port ${port} is unavailable. Stop its owner or select different ports.`)));
        probe.listen({host,port,exclusive:true},()=>probe.close(resolve));
      });
      if(!fs.existsSync(path.join(ui,'node_modules/vite/bin/vite.js'))) throw Error('Install HUD dependencies: cd ui/netclaw-visual && npm ci');
      const launch=(command,argv,cwd)=>{
        const child=spawn(command,argv,{cwd,env,stdio:'inherit',detached:process.platform!=='win32'}); children.push(child);
        child.once('error',()=>{console.error('HUD child could not start.');stop();process.exitCode=1;});
        child.once('exit',code=>{if(code)process.exitCode=code;stop();}); return child;
      };
      if(selected.kind==='hermes') {
        const authFile=path.join(selected.statePath,'companion-auth.json');
        let auth; try { auth=readPrivate(authFile); } catch(error) { if(error.code!=='ENOENT')throw error; auth={key:randomBytes(32).toString('hex')};writePrivate(authFile,auth); }
        if(!/^[a-f0-9]{64}$/.test(auth.key)) throw Error('Private companion credential is invalid.');
        env.NETCLAW_HERMES_HUD_API_KEY=auth.key;
        const base=path.join(selected.home,'python-runtimes/hermes-hud-agent');
        const source=env.NETCLAW_HERMES_SOURCE || path.join(base,'source');
        const python=env.NETCLAW_HERMES_PYTHON || path.join(base,'venv/bin/python');
        if(!fs.existsSync(python)) throw Error('Install the private companion first: ./scripts/install.sh --runtime hermes --add hermes-hud');
        const port=companionPort;
        if(auth.port!==port)writePrivate(authFile,{...auth,port});
        launch(python,[path.join(root,'mcp-servers/hermes-hud-mcp/hermes_api.py'),'--home',selected.home,'--source',source,'--installation',selected.installationId,'--port',String(port)],root);
        let ready=false;
        for(let n=0;n<100;n++) {
          if(children[0].exitCode!==null)break;
          try { const response=await fetch(`http://127.0.0.1:${port}/health/detailed`,{headers:{Authorization:'Bearer '+auth.key},signal:AbortSignal.timeout(500)}); const status=await response.json(); if(response.ok && status.ready && status.installationId===selected.installationId) {ready=true;break;} } catch {}
          await new Promise(resolve=>setTimeout(resolve,300));
        }
        if(!ready)throw Error('Hermes companion readiness failed. Verify the pinned source, selected configuration and installed tool runtimes.');
      }
      // Spec 209 FR-004: the private local key exists before server.js starts.
      const localKey=ensureLocalAccess(selected.home,selected.installationId);
      launch(process.execPath,['server.js'],ui);
      launch(process.execPath,['node_modules/vite/bin/vite.js'],ui);
      console.log(`${selected.kind} HUD sign-in (one use, 2 minutes): ${openUrl(`http://localhost:${ports.ui}`,localKey,selected.installationId)}`);
      console.log('Later sign-ins: netclaw hud open · Ctrl+C stops these HUD processes.');
    }
  }
} catch(error) { stop(); console.error(error.message); process.exitCode=1; }
