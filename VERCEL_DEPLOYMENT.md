# Deploying to Vercel

This project runs as a Django Python Function. PostgreSQL and S3-compatible
object storage are required in production; Vercel's function filesystem is
ephemeral.

## Configure Vercel

1. Create a Neon PostgreSQL database and an S3-compatible object-storage bucket.
2. Import this repository into Vercel and add the required environment variables
   from `.env.example` to the Production and Preview environments. Use Neon’s
   pooled connection string for `ASSETS_DATABASE_URL` or `DATABASE_URL`; Django
   also accepts the provided `ASSETS_POSTGRES_URL` and Prisma URL as fallbacks.
   The unpooled URL is intended for one-off migration commands. Set
   `DJANGO_SECRET_KEY` to a generated secret in Vercel's Project Settings >
   Environment Variables (a local `.env` value is not deployed). Generate one
   locally with
   `python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"`;
   add it for every environment serving the app, then redeploy. Do not commit
   the generated value. Add the actual Vercel and custom-domain hostnames to
   the host and CSRF variables.
3. Configure the storage endpoint, bucket, credentials, region, and public
   media domain for your object-storage provider. The app accepts either the
   `ASSETS_AWS_*` or standard AWS credential/endpoint/region names, but still
   requires `OBJECT_STORAGE_BUCKET`. Add the Gmail and Meetup credentials from
   `.env.example` if those integrations are enabled. To import event gallery
   photos from public Google Drive folders, enable the Google Drive API and set
   `GOOGLE_DRIVE_API_KEY` in the Vercel environment.
4. The `ASSETS_NEON_*`, `ASSETS_PG*`, and `ASSETS_VITE_NEON_AUTH_URL` entries
   document optional values supplied by the Neon/Vercel integrations. This
   Django app currently consumes the database URL and AWS aliases only; do not
   expose gateway tokens, passwords, or realtime secrets to browser code.
5. Deploy. Vercel runs `collectstatic` during the build, publishes the generated
   `staticfiles/` output directory, and routes requests to `api/index.py`.
6. Run `python manage.py migrate` once with the production environment
   variables, then create a Django admin user. Do not run migrations at
   function startup.
7. Copy the existing files under `media/` to the configured bucket, preserving
   their relative paths, before switching production traffic. New uploads will
   then be stored in that bucket.

The local SQLite database and `.env` are excluded from Vercel deployments.
The deployment starts with the Neon database; existing records and users must
be migrated separately if they are needed in production.
