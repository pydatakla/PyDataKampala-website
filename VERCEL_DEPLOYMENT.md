# Deploying to Vercel

This project runs as a Django Python Function. PostgreSQL and S3-compatible
object storage are required in production; Vercel's function filesystem is
ephemeral.

## Configure Vercel

1. Create a Neon PostgreSQL database and an S3-compatible object-storage bucket.
2. Import this repository into Vercel and add the environment variables from
   `.env.example` to the Production and Preview environments. Use Neon’s pooled
   connection string for `DATABASE_URL`; set `DJANGO_SECRET_KEY` to a generated
   secret. Add the actual Vercel and custom-domain hostnames to the host and CSRF
   variables.
3. Configure the storage endpoint, bucket, credentials, region, and public
   media domain for your object-storage provider. Add the Gmail and Meetup
   credentials from `.env.example` if those integrations are enabled.
4. Deploy. Vercel runs `collectstatic` during the build, publishes the generated
   `staticfiles/` output directory, and routes requests to `api/index.py`.
5. Run `python manage.py migrate` once with the production environment
   variables, then create a Django admin user. Do not run migrations at
   function startup.
6. Copy the existing files under `media/` to the configured bucket, preserving
   their relative paths, before switching production traffic. New uploads will
   then be stored in that bucket.

The local SQLite database and `.env` are excluded from Vercel deployments.
The deployment starts with the Neon database; existing records and users must
be migrated separately if they are needed in production.
