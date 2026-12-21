# 288 – Installer supply-chain hardening

Fork proposal. The operator must be able to install selected components without piping remote scripts into a shell, silently pulling changed Git branches, or granting downloaded binaries system privileges. A missing pin, incompatible platform, failed download, or mismatched source must stop the affected install before build or registration. Preserve existing user files. Keep AWS runtime credentials and other service behavior outside this change.
