# Plan

Use explicit build inputs and a separate virtual environment build stage.
Keep the application and interpreter root-owned. Run gNMI as a fixed non-root
UID with bounded writable scratch space. Drop capabilities and require
no-new-privileges on both Compose services. Verify effective configuration
offline with synthetic inputs and document operator migration and rollback.
