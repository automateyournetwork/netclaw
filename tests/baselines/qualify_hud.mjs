// Loopback-only origin for the real protected UI. The Python test owns the
// temporary installation, private bridge and single-use test certificate.
import fs from 'node:fs';
import path from 'node:path';
import https from 'node:https';
import {fileURLToPath} from 'node:url';
import {buildProtectedManifest, sha256} from '../../ui/netclaw-visual/src/hud-server/protected-assets.js';
import {createProtectedServer, readProtectedServerConfig} from '../../ui/netclaw-visual/src/hud-server/protected-server.js';

const home=fs.realpathSync(process.argv[2]), installationId=process.argv[3];
const dist=fileURLToPath(new URL('../../ui/netclaw-visual/dist',import.meta.url));
const save=(name,value)=>{
  const file=path.join(home,name);
  fs.writeFileSync(file,JSON.stringify(value),{flag:'wx',mode:0o600});
  return file;
};
const manifest=save('manifest.json',buildProtectedManifest(dist));
const tls=https.createServer({cert:fs.readFileSync(path.join(home,'cert.pem')),key:fs.readFileSync(path.join(home,'key.pem'))});
tls.listen(0,'127.0.0.1',()=>{
  const port=tls.address().port, origin='https://127.0.0.1:'+port;
  const configuration=save('hud.json',{schemaVersion:1,installationId,kind:'openclaw',home,origin,
    host:'127.0.0.1',port,dist,manifest,manifestSha256:sha256(fs.readFileSync(manifest))});
  const protectedServer=createProtectedServer(readProtectedServerConfig(configuration));
  tls.on('request',(req,res)=>protectedServer.emit('request',req,res));
  console.log(origin);
});
process.stdin.resume();
process.stdin.on('end',()=>{tls.closeAllConnections();tls.close();});
