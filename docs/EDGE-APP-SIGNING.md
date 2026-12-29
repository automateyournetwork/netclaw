# Signing the Edge app for a Catalyst 9300 (`app-hosting signed-verification` stays ON)

Status: **researched, script built and unit-tested locally, NOT yet tried on a switch.** Nothing here touched a device.
Every claim is tagged **[DOC]** (stated in a Cisco page, URL given), **[INFER]** (reasoned from docs) or **[GUESS]** (must be checked on the switch).

## 1. Read this first: the switch may only trust Cisco

* **[DOC]** "In Cisco IOS XE Amsterdam 17.3.3 and later releases, application hosting is enabled on the bootflash, however, only Cisco-signed applications are hosted." and "Cisco Catalyst 9000 Series Switches support multiple applications when hosted on the SSD. The applications must meet the following criteria: Cisco-signed" (Programmability Configuration Guide 17.18, Application Hosting: https://www.cisco.com/c/en/us/td/docs/ios-xml/ios/prog/configuration/1718/b-1718-programmability-cg/application-hosting.html).
* **[DOC]** "The application signature verification can be disabled only when the application hosting is using USB/SSD as media." (https://www.cisco.com/c/en/us/support/docs/switches/catalyst-9500-series-switches/222780-understand-app-hosting-on-catalyst-9000.html). The only documented Catalyst answers for non-Cisco apps are "disable verification" (`no app-hosting signed-verification` / `app-hosting verification disable`).
* **[DOC]** Generic IOx *does* support customer trust anchors: Local Manager > System Setting > Import Trust Anchor ("a .tar or .tar.gz certificate file") plus an "Enable Application Signature" switch; "apps are validated against this certificate ... If the validation fails, an app does not install" (https://www.cisco.com/c/en/us/td/docs/routers/access/800/software/guides/iox/lm/reference-guide/1-13/cisco-iox-local-manager-reference-guide-release-1-13/m_ui_reference.html, https://www.cisco.com/c/en/us/support/docs/cloud-systems-management/iox/212472-configure-iox-package-signature-validati.html).
* **No Cisco page I could read says the Catalyst 9000 IOS XE app-hosting subsystem accepts a customer trust anchor.** There is **no documented IOS XE CLI** (no named trustpoint, no `crypto pki import` tie-in, no `signed-verification` option) for this. A search result summarising a community thread says the Catalyst web UI has "IOX Manager GUI > System Settings > Application Signature Validation"; that suggests the IOx Local Manager is present, but the "Import Trust Anchor" page on a 9300 on IOS XE 26.02.01 is **[GUESS]**.
* Consequence, stated plainly: **if the 9300's IOx Local Manager has no Import Trust Anchor page (or ignores it), a package signed with our own certificate cannot install, and the only options are Cisco signing (not available to us) or turning verification off.** Test step 3 below tells you which world you are in before you invest anything else.

## 2. What the "system flash" wording probably means

* **[DOC]** Cisco-signed-only applies to *bootflash/internal flash* (above). Third-party apps are only allowed on external USB/SSD ("Internal flash is not supported for third-party applications", Cisco Live BRKOPS-2490: https://www.ciscolive.com/c/dam/r/ciscolive/emea/docs/2024/pdf/BRKOPS-2490.pdf).
* **[INFER]** The check is on the *media the app will run from*, not on where the package file lives. `app-hosting install appid X package usbflash1:Y` only names the source; Cisco documents installing from `flash`, `bootflash`, `usbflash0/1`, `harddisk` (17.18 guide above). Your command already used `usbflash1:`, and still got "system flash", so the likely cause is that IOx is currently using **flash as its app media** (SSD not selected/healthy for IOx), which would also explain why the "verification can be disabled only on USB/SSD" restriction matters. **[GUESS]** Check before anything else (read-only): `show app-hosting infra`, `show iox-service`, `show app-hosting resource`, `dir usbflash1:` (must be ext4, shown as a disk the IOx service uses). If IOx reports flash as media, fix that first (re-format SSD ext4, `iox` off/on); only then does the signature question reduce to "is our CA trusted".
* Do **not** expect signing to fix a flash-media problem: on flash, only Cisco-signed apps are allowed, so a customer-signed app would still be rejected.

## 3. Package format

* **[DOC]** An IOx package is `package.tar` with `package.yaml` (descriptor), the payload, optional `package.mf` (manifest of SHA1/SHA256 digests, format "roughly based on OVF") and optional `package.cert`. `ioxclient package --rsa-key key.pem --certificate cert.pem .` writes `package.mf`, `package.cert` (the signature of `package.mf` plus the developer certificate) and `package.tar` (https://developer.cisco.com/docs/iox/package-signature/, https://developer.cisco.com/docs/iox/package-format/ via search excerpt; these pages are JS-rendered and could not be fetched in full).
* **[DOC]** `package.cert` holds `SHA1(package.mf)= <signature>` followed by the developer certificate in PEM (DevNet Package Format, search excerpt). Cisco's walkthrough uses **SHA256** and RSA 2048 for everything (212472 above). The Catalyst error text mentions `package.cert` **or `package.sign`**; where `package.sign` comes from is undocumented **[GUESS]**.
* **[DOC]** Catalyst installs a plain tarball directly: `app-hosting install appid MYAPP package usbflash1:MYAPP.tar` (222780 page above). Docker apps can also be wrapped with `ioxclient docker package <image> package.yaml` -> `package.tar`, then `app-hosting install appid X package bootflash:package.tar` (https://www.cisco.com/c/en/us/support/docs/cloud-systems-management/iox/223201-deploy-an-iox-application-using.html; needs Docker Engine <= 24.0.9 for ioxclient).
* **[INFER]** Our current install is the "plain docker tar" path: the switch builds the IOx package itself, so there is nowhere for a developer signature. Hence the error. A signed install therefore needs an IOx `package.tar` wrapping the image.
* **[GUESS]** The member name of the docker image inside a docker-type package (the script uses `rootfs.tar`, `--payload-name` overrides it) and the exact `package.yaml` for docker type. Our tarball is an OCI layout (`blobs/`, `index.json`, `manifest.json`), also not confirmed to be accepted inside a package.
* **Best way to remove these guesses (recommended):** download `ioxclient` from Cisco DevNet (needs Cisco login; not installed here), run `ioxclient docker package` on a tiny image, `tar tf` / `tar xOf` the result, and compare file names, `package.yaml` and `package.mf`/`package.cert` text with what the script writes. Adjust `PAYLOAD_NAME`, `build_package_yaml`, `build_manifest`, `build_package_cert` accordingly. Alternative: let ioxclient do the whole job (`ioxclient package --rsa-key <key> --certificate <cert> .`) and use our key/cert (`--key/--cert` of the script match its inputs).

## 4. Certificate requirements

* **[DOC]** RSA 2048, SHA256; a CA (self-signed is fine for lab) signs the application certificate; one key pair per app; all apps signed by the same CA are valid; DN fields populated; use a company CA in production.
* **[INFER]** The script gives the CA `CA:TRUE, keyCertSign` and the leaf `CA:FALSE, digitalSignature`, with **no EKU** (a Go-based verifier checks serverAuth by default and would reject a codeSigning-only leaf). Not confirmed against the switch.
* Trust anchor bundle **[DOC]**: `trustanchorv1.tar.gz` containing `ca-chain.cert.pem` (PEM chain, may also hold a CRL) and `info.txt` (free text, e.g. `iox app root ca v1`). The script writes this file.

## 5. Build

```bash
python3 scripts/catalyst-edge/catalyst_edge_sign.py \
  --in  build/catalyst-edge/netclaw-edge.tar \
  --out build/catalyst-edge/netclaw-edge-signed.tar
```

First run creates `~/.local/share/netclaw/edge-signing/` (0700; `ca-key.pem`, `app-key.pem` 0600; `ca-cert.pem`, `app-cert.pem`, `trustanchorv1.tar.gz`). It never overwrites existing keys. Back the directory up: losing the CA key means re-importing a new trust anchor. It verifies the signature locally with openssl and prints OK/FAILED; that proves our file is self-consistent, **not** that the switch accepts it.

## 6. Switch side (no device was touched; run these yourself)

Step A, read-only diagnosis:

```
show app-hosting infra
show iox-service
show app-hosting resource
dir usbflash1:
```

Step B, trust anchor. Only route known from docs is the IOx Local Manager **[GUESS for IOS XE 26.02.01]**: browse to the switch's IOx Local Manager (WebUI > Configuration > Services > Application Hosting > IOx / Local Manager, login with a privilege-15 account; needs `iox` and `ip http secure-server`), then System Setting > Import Trust Anchor > choose `trustanchorv1.tar.gz`; tick Application Signing Validation Enabled; Save. (CLI equivalent exists only for the standalone ioxclient: `ioxclient platform signedpackages trustanchor set trustanchorv1.tar.gz`, `ioxclient platform signedpackages enable`, [DOC 212472]; it talks to the Local Manager API, so it may work against the switch if the Local Manager is reachable; untested.)

**Decision point:** if no Import Trust Anchor page exists, stop. Our certificate cannot be trusted; report back (options: Cisco-signed route, a TAC/Cisco case asking how a customer CA is installed on 9300, or the owner revisiting the decision to keep verification on).

Step C, copy and install the signed package (verification stays enabled):

```
app-hosting install appid netclaw_edge package usbflash1:netclaw-edge-signed.tar
show app-hosting list
```

Step D, undo / remove:

```
app-hosting stop appid netclaw_edge
app-hosting deactivate appid netclaw_edge
app-hosting uninstall appid netclaw_edge
delete usbflash1:netclaw-edge-signed.tar
```

Remove the trust anchor through the same Local Manager page (re-import an empty/other anchor or untick Application Signing Validation; no IOS XE CLI is documented). Do **not** run `no app-hosting signed-verification` or `app-hosting verification disable`: the owner decided verification stays on.

## 7. Sources

* https://www.cisco.com/c/en/us/support/docs/cloud-systems-management/iox/212472-configure-iox-package-signature-validati.html (CA/leaf openssl steps, trust anchor format, ioxclient package/sign)
* https://developer.cisco.com/docs/iox/package-signature/ and https://developer.cisco.com/docs/iox/package-format/
* https://www.cisco.com/c/en/us/td/docs/routers/access/800/software/guides/iox/lm/reference-guide/1-13/cisco-iox-local-manager-reference-guide-release-1-13/m_ui_reference.html
* https://www.cisco.com/c/en/us/td/docs/ios-xml/ios/prog/configuration/1718/b-1718-programmability-cg/application-hosting.html
* https://www.cisco.com/c/en/us/support/docs/switches/catalyst-9500-series-switches/222780-understand-app-hosting-on-catalyst-9000.html
* https://www.cisco.com/c/en/us/support/docs/cloud-systems-management/iox/223201-deploy-an-iox-application-using.html
* https://www.ciscolive.com/c/dam/r/ciscolive/emea/docs/2024/pdf/BRKOPS-2490.pdf
* Cisco Community threads (403 to our fetcher; only search excerpts seen): disable app validation (…/td-p/4886872), BIND9 Cisco-signed apps (…/m-p/5358521).
