"""Canonical version identifiers for the legal documents users accept at
registration. Bump the relevant constant whenever the Terms of Use / Privacy
Policy text changes - and mirror the new value in
``vezilka-fe/lib/copy/legal.js`` so the version recorded on acceptance matches
the text actually shown. The accepted version is stored on the User
(``terms_version`` / ``privacy_version``) and in the audit log, so we can prove
which document text a given user agreed to."""

TERMS_VERSION = "2026-06-23"
PRIVACY_VERSION = "2026-06-23"
