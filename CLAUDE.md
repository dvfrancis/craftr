# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

Craftr is a Django 5.2 site for a fictional three-day digital-crafting event. Visitors browse a diary of event days, drill into individual classes, and register an account to enrol on them. Deployed on an AWS EC2 box behind Gunicorn; uploaded images live in a private S3 bucket served through CloudFront at `media.craftr.dominicfrancis.co.uk`, and transactional email goes through Amazon SES.

## Commands

```bash
pip3 install -r requirements.txt
python3 manage.py migrate
python3 manage.py createsuperuser
DEBUG=True python3 manage.py runserver   # admin at /admin
python3 manage.py makemigrations     # after any models.py change
```

There is **no virtualenv, no `.env`, and no local database** checked in. Build the virtualenv with `python3.12`: `psycopg2-binary==2.9.10` has no wheel for 3.14 and will not build without the PostgreSQL headers, so `pip install -r requirements.txt` fails on a machine whose `python3` is 3.14. Both `manage.py` and `runserver` need `DATABASE_URL` and `SECRET_KEY` set before they will start (see Configuration). Local `runserver` also needs `DEBUG=True`: with `DEBUG` false, every request is redirected to https and the cookies are marked `Secure`, so nothing works over plain http.

### Tests

```bash
python3 manage.py test --settings=craftr.test_settings
```

Tests span all eight apps; the runner reports the count. **The `--settings` flag is not optional.** `craftr/test_settings.py` does five things the suite cannot run without: it defaults `SECRET_KEY` and `DATABASE_URL` so no environment is needed, it swaps the staticfiles backend, it points default file storage at memory, it turns off `SECURE_SSL_REDIRECT`, and it pins the security settings to their production values.

The staticfiles swap matters. Production uses `CompressedManifestStaticFilesStorage`, which resolves every `{% static %}` tag through `staticfiles.json`. Tests never run `collectstatic`, so without the override every test that renders a template dies with `Missing staticfiles manifest entry`.

The `ssl_require` flag in `DATABASES` is conditional on the URL scheme for the same reason: SQLite's driver rejects `sslmode`, so a hardcoded `True` made any local test database impossible. Production still gets `sslmode: require`, since its URL is `postgres://`.

Manual verification is still recorded in `TESTING.md` (per-template walkthroughs, user-story checks, browser matrix, fixed-bug log), and still worth extending; the suite covers behaviour, not appearance.

One trap is written into `register/tests.py` and worth knowing before touching that file: a `User` caches its profile, so the issue #105 regression passes against the broken code unless the instance is reloaded from the database first.

### Linting

Python is held to PEP 8 at a 79-character limit — every module in the repo already wraps to it, including long setting names split across parenthesised strings. `README.md`/`TESTING.md` cite the Code Institute Python Linter (`https://pep8ci.herokuapp.com/`) and the Flake8 VS Code extension. There is no `setup.cfg`, `.flake8`, or `pyproject.toml`, so `flake8` runs on defaults.

## Architecture

`craftr/` is the project package (settings, root URLconf, WSGI/ASGI, shared `base.html`, site-wide CSS/JS). Eight apps sit at the repo root, each mounted at its own prefix in `craftr/urls.py`.

Only four apps own models; the rest are view-and-template only:

- **diary** — `EventDay` (date, title, description). The title is unique compared without regard to case, via a `UniqueConstraint` on `Lower('day_title')`. Before issue #127 that constraint carried an always-true `condition` and folded no case at all, so the name it has always had only became true then.
- **details** — `EventClass` (FK to `EventDay`, start/end times, difficulty, instructor, two `ImageField`s under `classes/` and `instructors/`) and `Enrolment` (unique user × class).
- **register** — `UserProfile`, one-to-one with `auth.User`, carrying location, experience level and an `ImageField` photograph under `profiles/`.
- **contact** — `Contact`, a stored copy of every contact-form submission.

`home`, `faq`, `login`, `account` render pages and hold no models.

The data flow is `EventDay → EventClass → Enrolment`. `details.enrol` is the hub: it serves the class detail page and handles both enrol and withdraw as POSTs on the same URL, keyed on an `action` field. `account.user_details` reads the other direction, listing a user's enrolments ordered by event date then start time.

`UserProfile` is created by a `post_save` signal on `User` in `register/models.py`, so a profile always exists for `request.user.profile`. The handler uses `get_or_create`, so a `User` whose profile was deleted (which the admin allows) is repaired on its next save rather than raising, and it returns early on `raw=True` so `loaddata` is not disrupted. Both were issue #105.

Error pages are wired project-wide via `handler404`/`handler500` in `craftr/urls.py`, pointing at `craftr/views.py`. Django only reads those names from the root URLconf; the eight per-app copies that used to shadow them were inert and were removed in issue #109.

Security headers (issue #145): `SecurityMiddleware` sends HSTS only on secure requests, so it relies on `SECURE_PROXY_SSL_HEADER` and the `X-Forwarded-Proto` header that nginx sets. The deploy smoke test sends that header as well, which is why `SECURE_SSL_REDIRECT` does not fail it. `craftr/middleware.py` adds the Content Security Policy and the Permissions Policy from settings, because Django 5.2 has no setting for either. Any new external host (a script, font, image or analytics endpoint) must be added to `CONTENT_SECURITY_POLICY`, and inline `<script>` or `style=""` attributes will be blocked once the policy is enforced. `craftr/test_settings.py` turns `SECURE_SSL_REDIRECT` off, because the test client sends plain http.

Page CSS lives in `craftr/static/craftr/css/<page>.css` and is loaded through `{% block extra_css %}`; `base.css` holds the shared design system. Google Analytics is never in the HTML: `base.js` injects it only after the `craftr_consent` cookie is `granted`.

### Reverse-accessor naming

`EventClass.event_day` uses `related_name="event_day"`, so from an `EventDay` instance the classes are reached as `day.event_day.all()` — the accessor reads like the forward field, not like a collection. `diary/diary.html` relies on this. `Enrolment` uses `related_name="enrolments"` (from a class) and `related_name="enrol_status"` (from a user).

## Configuration

Everything comes from the environment. `settings.py` calls `load_dotenv()` only when a `.env` file exists in the working directory.

| Variable | Notes |
| --- | --- |
| `SECRET_KEY` | No default. |
| `DATABASE_URL` | Parsed by `dj_database_url`. `ssl_require` is on for every scheme except `sqlite`, so a plain local Postgres without TLS is still rejected, while `sqlite://` works for the test suite. |
| `DEBUG` | String comparison against `'True'`; anything else is false. |
| `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS` | Comma-separated. Defaults preserve the old hardcoded Railway/Vercel values so unset behaves as before. |
| `SITE_URL` | Origin for canonical links, Open Graph URLs and JSON-LD. Defaults to `https://craftr.dominicfrancis.co.uk`. The `Host` header is never used for these, so an alias cannot declare itself canonical. |
| `SECURE_HSTS_SECONDS` | HSTS max-age when `DEBUG` is false. Defaults to `3600`. Raise it to `31536000` after a week with no problems. |
| `CSP_REPORT_ONLY` | Anything except `false`, `0` or `no` (the default is `True`) sends `Content-Security-Policy-Report-Only`. Set `False` to enforce the policy once the browser console shows no violations. |
| `AWS_STORAGE_BUCKET_NAME`, `AWS_S3_REGION_NAME`, `AWS_S3_CUSTOM_DOMAIN` | All default to the production values, so unset works. No AWS credentials are read: boto3 uses the EC2 instance role. |

`DEBUG` also selects the email backend: console when true, `django_ses.SESBackend` (region `eu-west-2`) when false. SES needs no credentials in the app — django-ses uses boto3, which picks up the EC2 instance role. `AWS_SES_AUTO_THROTTLE` is deliberately `None` because django-ses's throttling calls `ses:GetSendQuota`, which cannot be scoped to a resource.

`DEFAULT_FROM_EMAIL` is `craftr@dominicfrancis.co.uk`; the whole domain is DKIM-verified in SES. The contact form sends *from* and *to* that address and sets `reply_to` to the visitor, because the visitor's address is not one SES may send as. It saves the submission first and swallows send failures, so a bounced notification never shows the visitor an error.

## Deployment

`.github/workflows/deploy.yml` fires on push to `main` (or manual dispatch) and holds a `deploy-craftr` concurrency group so two merges cannot overlap. It stores no AWS keys: it exchanges a GitHub OIDC token for temporary credentials via `aws-actions/configure-aws-credentials@v6`, assuming `arn:aws:iam::115019371912:role/github-actions-deploy-craftr` in `eu-west-2`. Both the role and the SSM document are per-repository, so nothing here is shared with the other apps on the box.

The workflow then runs `aws ssm send-command --document-name DeployCraftr --instance-ids i-07bca300c5bb852d9` and polls with `get-command-invocation` rather than `aws ssm wait`, so the remote script's stdout and stderr land in the workflow log whether the deploy passes or fails. **The deploy script itself lives on the EC2 box, not in this repo** — it pulls the commit, installs, migrates (snapshotting the database first if the schema changed), restarts, smoke-tests, and rolls back on failure. Changing deploy behaviour usually means changing that script, not this workflow.

**The IAM role is defined in `apps-box-config/infra/github-actions-deploy-role.yaml`, a different repository.** Change it there and apply the stack; do not edit it by hand in the console. Its trust policy matches the OIDC subject claim as an exact string and pins the repository *name* as well as its immutable ID, so renaming or moving this repo can break deploys. The failure is opaque — `Not authorized to perform sts:AssumeRoleWithWebIdentity` names neither the repository nor the condition that did not match. This has already happened once, to `kanban`.

`Procfile` (`web: gunicorn craftr.wsgi`) is a leftover from Heroku/Railway hosting and is not used by the current AWS deploy.

The privacy policy promises contact messages are deleted after 12 months: `python3 manage.py purge_contacts` (with `--dry-run` to preview) does it, and runs daily at 03:00 UTC from the systemd timer `craftr-purge-contacts.timer` on the EC2 box, outside this repo. Amazon Linux 2023 has no cron. The service unit skips the run while `contact/management/commands/purge_contacts.py` does not exist.

## Traps

`STATIC_ROOT` is reproducible. `STATICFILES_DIRS` now points at `craftr/static`, and the deploy runs `collectstatic`, so **editing `craftr/static/craftr/base.css` or `base.js` is enough**; the copy under `staticfiles/` is regenerated on deploy and does not need editing by hand. (Before August 2026 it did, because `STATICFILES_DIRS` pointed at a `BASE_DIR/'static'` that has never existed and the project package `craftr` is not in `INSTALLED_APPS`, so `AppDirectoriesFinder` never reached it either.)

**Static storage uses WhiteNoise's manifest backend.** `STORAGES` in `settings.py` sets `CompressedManifestStaticFilesStorage`, which resolves every `{% static %}` tag through `staticfiles.json` and raises `ValueError` on a miss. A deploy that skipped `collectstatic` would therefore take the whole site down rather than one page. The deploy script does run it, and the 29 `{% static %}` references across all templates all resolve under `craftr/static/craftr/`, which is why the trade was judged acceptable in issue #111. There were three when that judgement was made; the decorative images from #112 and the per-page CSS and JS from #97 and the font preload from #146 account for the rest. It is still the reason `craftr/test_settings.py` has to swap the backend out: tests never run `collectstatic`, so every template render would otherwise fail.

**`requirements.txt` holds 16 pins and no more.** It carried 43 until issue #107, including `django-allauth`, `django-ckeditor`, `crispy-forms`, `django-star-ratings`, `stripe` and `django-countries`, none of which the code ever used. Bootstrap and Font Awesome were removed in issue #97, so no front-end framework is loaded from a CDN. The Gabarito and Figtree fonts are self-hosted WOFF2 files in `craftr/static/craftr/fonts/`, declared with `@font-face` at the top of `base.css` (issue #146), so no font or stylesheet comes from another origin. Uploaded images still come from the media CDN, and Google Analytics loads after consent. The OFL licence files sit beside the fonts.

## Conventions

Every module, class, view and non-trivial method carries a Google-style docstring with `Args:`/`Returns:`/`Raises:` sections; match that when adding code. Comments in `settings.py` and the contact view explain *why* a non-obvious choice was made rather than what the line does — preserve that style. User-facing strings are British English (`enrolment`, `Enrol`), matching `LANGUAGE_CODE = 'en-gb'`. Form validation errors show inline next to the form, tied to the field with `aria-describedby`; all other feedback goes through `django.contrib.messages` and surfaces as sticker toasts built by `base.js` from `base.html`.

Work happens on branches named `feat/`, `fix/`, `chore/`, `ci/` or `docs/` and lands on `main` by pull request; commits use Conventional Commit prefixes. Merging to `main` deploys to production immediately.

## Media

Uploaded images are `ImageField`s stored in the `craftr/` folder of the private
`portfolio-dominicfrancis` S3 bucket, served through CloudFront at
`media.craftr.dominicfrancis.co.uk`. The bucket is shared: `hi-lo/` and
`older-and-wider/` are static sites in the same bucket, each with its own
distribution, and `the-cult-film-club/` is another Django application.

That `craftr/` segment is `AWS_LOCATION` in `settings.py`, not part of any
`upload_to`. `S3Storage` adds it when it builds a key and strips it when it
hands the name back, so the database still stores `classes/example.webp`. The
two static tenants reach their folder through a CloudFront `OriginPath`
instead. **Never set both.** An origin path here would ask S3 for
`craftr/craftr/...`, and the fault only appears on the next upload.

The three `upload_to` prefixes (`classes/`, `instructors/`, `profiles/`) are
also named in `infra/media-permissions.yaml`, which scopes the instance role's
write access to exactly `craftr/` plus those paths — change one without the
other and every upload is denied with an error that names no permission. The
grant stops at the folder, so the apps box cannot write to a neighbouring
tenant. Delete is granted on `profiles/` only, because `register/models.py`
deletes a profile's photograph when the profile is deleted (issue #97).

`classes/` and `instructors/` replicate to a backup account. `profiles/` does
not, on purpose: the replica is held under an Object Lock in compliance mode,
which nobody can shorten, so a replicated photograph would outlive an erasure
request. Those rules live on the bucket, in
`dominic-francis/infra/portfolio-bucket.yaml`, because replication is
configured on the source bucket and this repository does not own it.

The bucket policy is in that same file for the same reason. S3 allows one
policy document per bucket, so `infra/media-cdn.yaml` here declares none;
adding a distribution means editing the other repository.

`python3 manage.py erase_orphan_photographs` lists, and with `--erase`
erases, every object under `profiles/` that no `UserProfile` references, which
covers photographs orphaned before erasure existed and erasures that failed.
It needs the IAM stack applied (it lists versions). Run it first without
`--erase` to list, then with `--erase`, on the production box only: it
refuses to erase when no profile references a photograph, because that means
every file would look orphaned, which is the sign of the wrong database. Run
it once after deploy and again after any `photograph_erase_failed` log line.

The folder holds only genuinely uploaded content. Decorative images (page
backgrounds, the six landing-page photographs, the logo, and the three
placeholder images) live in `craftr/static/craftr/images/` and are served by
WhiteNoise. Fallbacks for records with no image come from the
`DEFAULT_CLASS_IMAGE_URL`, `DEFAULT_INSTRUCTOR_IMAGE_URL` and
`DEFAULT_PROFILE_IMAGE_URL` settings.

**`ImageField.url` raises `ValueError` when the field is empty, and a
`|default:` filter cannot catch it** — the exception happens during variable
resolution, before any filter runs. Templates must guard with `{% if %}`.

Cloudinary was removed in issue #112. Historical migrations that referenced
`CloudinaryField` now use `CharField(max_length=255)`, which produces an
identical column; do not reintroduce the import, or `migrate` breaks on a
fresh database. The reverse of `details/0012` and `register/0004` still runs
but leads nowhere, since the package is gone: recovery means restoring a
snapshot, not migrating backwards.

## Commit credits

Commits and pull requests must not credit an AI tool. Do not add a `Co-Authored-By` trailer, a session link or a "Generated by" line. `.claude/settings.json` sets this for cloud sessions, which cannot read the settings on a local machine. The author of each commit is Dominic Francis.
