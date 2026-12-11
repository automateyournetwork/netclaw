# App Store Connect Listing — Draft Copy

Paste-ready draft for the "Prepare for Submission" version page. Edit freely — this is a
starting point grounded in what the app actually does, not generic boilerplate.

## App Name (30 char max)
```
NetClaw Mobile
```

## Subtitle (30 char max)
```
Network Ops, From Your Pocket
```

## Promotional Text (170 char max — can be changed anytime without a new build)
```
Ask your NetClaw Border a question by voice or text, approve changes with Face ID, and get
answers pushed straight to your phone — from anywhere.
```

## Description (4000 char max)
```
NetClaw Mobile is the companion app for your own self-hosted NetClaw Border — a network
automation assistant you run and control. It is not a standalone consumer app and does not
connect to any NetClaw-operated service: everything you do in this app talks directly, and
only, to the Border you already set up.

WHAT YOU CAN DO
• Ask your Border a question by typing, or by voice through Siri
• Get pushed notifications the moment your Border has an answer, even when the app is closed
• Review and approve pending actions with Face ID or Touch ID before they're sent to your Border
• Send a photo, video, or audio capture straight to your Border for it to analyze
• Keep a searchable history of every conversation and approval
• Check your Border's health from Home Screen, Lock Screen, and Control Center widgets
• See live status and reply from your Apple Watch

BUILT FOR OPERATORS WHO SELF-HOST
Your enrollment credentials live in your device's Keychain. Your conversation history stays on
your phone. Nothing about what you ask or what your Border answers passes through any server
this app's developer controls — see the in-app Privacy Policy for details.

REQUIRES A NETCLAW BORDER
You'll need a NetClaw Border already running to enroll this app — scan its QR code to connect
your phone. If you don't have one yet, set one up first.
```

## Keywords (100 char max, comma-separated, no spaces after commas)
```
network,automation,devops,netops,bgp,siri,approval,widget,watch,border,self-hosted,assistant
```

## Support URL
```
https://github.com/automateyournetwork/netclaw/issues
```

## Marketing URL (optional)
```
https://github.com/automateyournetwork/netclaw
```

## Privacy Policy URL
```
https://automateyournetwork.github.io/netclaw/privacy-policy.html
```

## What's New in This Version (for this build)
For **2.0.0 (9)**, which needs a NetClaw 2.0 Border for the team features below.
```
NetClaw 2.0 brings your whole team onto one Border.

• Sign in as yourself: use a local account or your company's single sign-on. The app shows
  who you are signed in as, your role and how you signed in.
• Your own workspace: your conversations and personal memory stay private to you, and
  content is clearly labeled Personal or Shared. Actions your role does not allow are hidden.
• Signed notifications: your Border signs every notification, and the app checks the
  signature before showing its content. Anything unsigned appears only as a short "new
  activity" notice, and the details arrive securely when the app syncs.
• Version check: if your Border needs a newer app, NetClaw says so and offers Update NetClaw.
• Remove this device now also deletes the device's identity key.
```

## Category suggestions
- **Primary**: Utilities
- **Secondary**: Productivity (or Business, if that fits your positioning better)

## Age Rating questionnaire — likely answers
Given this app has no user-generated content shared with other users, no gambling, no mature
content, and no social features: everything should be "None" across the questionnaire, landing
at **4+**. Double-check in App Store Connect since Apple's questionnaire wording changes.

## Export Compliance
This app uses only standard HTTPS/TLS (via its own self-hosted Border connection) and Apple's
own frameworks — no custom cryptography. The standard answer is: **Yes, it uses encryption**,
then **Yes, exempt** (standard/HTTPS encryption exemption), same as the vast majority of apps.
Confirm against Apple's current questionnaire wording at submission time.
