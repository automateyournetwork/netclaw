# Observations

The gNMI image copied the entire build context and gave the service user
ownership of the application. Its build compiler remained in the runtime.
The example used an unrestricted Docker run command without interactive stdin.
The gateway already chooses an unprivileged user and uses ports above 1024.
Its provisioning code and upstream runtime require writable state, so a
read-only root is only applied to the standalone gNMI service.
