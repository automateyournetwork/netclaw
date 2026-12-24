# Plan

Reuse the bounded SHA-256 artifact installer for official uv and gtrace releases. Read existing Git and Hermes compatibility pins, supplement missing origins with full commit IDs, and share checks across setup modes. Keep system packages under the operating system package manager. Isolate download and build environments, update effect digests and test offline with disposable files.
