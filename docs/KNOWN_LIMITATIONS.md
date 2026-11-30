# Known limitations

## Product and domain

* **Tax treatment is unverified.** Aadat (commission) is charged 5 % GST under SAC 9986 when the
  toggle is on. Commission-agent services for agricultural produce may be exempt under
  Notification 12/2017-CT(R); a tax professional should confirm before real use. The GST rate is
  fixed at 5 %; only on/off is configurable.
* **Who pays which charge is fixed:** APMC fee, RDF and aadat are charged to the buyer; hamali and
  tulai to the farmer. States differ; only the rates are configurable.
* Labour charges can exceed the gross value of a tiny lot, giving a negative farmer payable. It is
  shown as computed, not blocked.
* One buyer and one rate per lot. Partial sales use **Split Lot** before weighment.
* Settlement uses the fee schedule in force at finalization. Finalized lots keep their figures if
  fees change later.

## Voice and language

* There is **no server-side speech recognition without a cloud key.** The mic uses Gemini/Wispr
  when a key is set; otherwise the browser's own speech recognition, which in Chrome and Edge needs
  internet. Fully offline input means typing.
* **Offline mode is a queue, not offline processing.** Entries are stored on the device
  (localStorage / IndexedDB, per workspace) and parsed only when synced. The queue survives reloads
  but not clearing browser data, and the operator gets no parse feedback until sync.
* The local parser understands Hindi/Hinglish/Marathi number words 1–99 with sau/hazar/lakh and
  saade/sava/paune, and Tamil/Tanglish compounds. Misspelt number words are not recognised; the
  surrounding digits are then used, which the band check catches only if the result is out of band.
* Entity matching is fuzzy (difflib + phonetic key). Two registry entries with very similar names
  can be confused; give them distinct aliases.
* Crops registered without a modal band are accepted at any rate (operator's configuration).
* Gemini model names (`gemini-3.5-flash`, `gemini-3.1-flash-lite`) are configuration, not verified
  by the test suite; the live provider path has not been exercised in this repository's tests.

## Security and operations

* Access control is a per-workspace numeric PIN with non-expiring tokens; there are no user
  accounts, roles or per-user audit trail. Voice events are logged per workspace, not per person.
* PIN throttling and all state are per process; running several workers/instances needs a shared
  store for the throttle.
* No general rate limiting; an open workspace on a public deployment with AI keys can consume
  Gemini quota.
* Rotating `APP_SECRET` invalidates all PINs.
* No database migrations framework; schema changes are additive `ALTER TABLE` statements in
  `init_db`.
* PostgreSQL support is exercised only by code review; the automated tests run on SQLite.
* Lot numbers are assigned as `MAX(lot_id) + 1`; two simultaneous creations can collide and the
  second gets `409`.
