# Findings and constraints

Both textual and Genie version parsing guessed IOS on missing evidence. The service also skipped unrecognized devices in a full testbed and let targeted requests attempt the IOS path. A dedicated ASA, BIG-IP or NetScaler section already supplies a platform type. A generic device map needs positive identification.
