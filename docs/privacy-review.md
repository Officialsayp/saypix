# Privacy notice — review gate / Проверка перед публикацией

The bilingual `src/privacy.html` is a technically grounded privacy-notice
candidate. Do not equate its existence with full legal compliance. The owner
must review and complete the following inventory before publishing it as a
formal privacy policy.

## Confirmed from repository code and documentation

- Static HTML/CSS and first-party JS, no account registration or data-entry
  forms, no integrated client-side analytics or advertising scripts in the
  reviewed website code.
- `src/curtain.js` writes `preferred-language` to localStorage and
  `language-scroll` to sessionStorage; `src/boot.js` consumes and removes
  the latter, applies it only when the path matches and the value is under
  ten seconds old.
- Public contact information is in `src/content.js`.
- Nginx/Selectel direct hosting and Cloudflare DNS are documented in
  the recovery runbook; the runbook also records Proton Mail DNS history.
  Current live server and account settings have not been independently
  inventoried during this change.

## Owner / VPS verification required

- Confirm actual operator identity/contact and applicable jurisdictions;
  assess whether Russian 152-FZ, GDPR or other legal obligations apply,
  including required notices, lawful bases and any regulator notification.
- Inspect active Nginx access/error log settings, actual logged fields,
  retention/rotation and access controls; verify upstream and hosting logs
  separately. Do not publish raw logs or IP addresses.
- Confirm actual hosting/DNS/email providers, regions, recipients/processors,
  any cross-border transfers, retention and deletion procedures for logs
  and correspondence, including backups.
- Confirm whether any analytics, cookies, embedded integrations or other
  processing exist outside the repository. Review rights/contact procedure
  and security measures against real operation.
- Complete the notice with verified particulars as required by applicable
  law, obtain legal review when appropriate, and record approval. Do not
  add a fake business, invented legal basis or arbitrary retention period.

Useful read-only checks on the authorized host (inspect output locally):
`sudo nginx -T`, `sudo logrotate -d /etc/logrotate.conf`, and the active
backup/service configuration. Never include secrets or actual visitor records
in Git. Verify email provider settings from the owner account.
