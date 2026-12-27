# Run package builds without the provider credentials imported during onboarding.
# Keep explicit package sources and setup-owned caches, not arbitrary shell state.
netclaw_build() (
    local key
    for key in $(compgen -e); do
        case "$key" in
            HOME|PATH|LANG|LC_ALL|TMPDIR|USER|LOGNAME|SSL_CERT_FILE|SSL_CERT_DIR|REQUESTS_CA_BUNDLE|NODE_EXTRA_CA_CERTS) ;;
            XDG_CACHE_HOME|XDG_DATA_HOME|XDG_CONFIG_HOME|XDG_STATE_HOME|UV_CACHE_DIR|UV_PYTHON_INSTALL_DIR|UV_MANAGED_PYTHON) ;;
            NPM_CONFIG_CACHE|NPM_CONFIG_PREFIX|NPM_CONFIG_USERCONFIG|PIP_CONFIG_FILE|PIP_INDEX_URL|PIP_EXTRA_INDEX_URL|PIP_FIND_LINKS|PIP_NO_INDEX|PIP_CERT|PIP_CACHE_DIR) ;;
            *) export -n "$key" || return 1 ;;
        esac
    done
    "$@"
)
