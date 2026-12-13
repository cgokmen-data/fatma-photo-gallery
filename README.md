This is a [Next.js](https://nextjs.org) project bootstrapped with [`create-next-app`](https://nextjs.org/docs/app/api-reference/cli/create-next-app).

## Getting Started

First, run the development server:

```bash
npm run dev
# or
yarn dev
# or
pnpm dev
# or
bun dev
```

Open [http://localhost:3000](http://localhost:3000) with your browser to see the result.

You can start editing the page by modifying `app/page.tsx`. The page auto-updates as you edit the file.

This project uses [`next/font`](https://nextjs.org/docs/app/building-your-application/optimizing/fonts) to automatically optimize and load [Geist](https://vercel.com/font), a new font family for Vercel.

## Photo processing

On Windows, create and activate a virtual environment, then install the Python dependencies:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Copy `sync/config.local.example.json` to `sync/config.local.json` and set `source_folder` to the local OneDrive-synced photo folder. Then run the processor from the project root:

```powershell
python -m sync.sync
```

The processor writes WebP images, thumbnails, and `public/gallery/metadata.json`. Each new metadata entry includes `album` (the source file's parent folder) and `relativePath` (the path relative to the configured source folder, using forward slashes). Both fields are optional when reading older metadata. If a photo has no usable EXIF capture date, its file modification time is recorded in UTC. Failed images are logged and excluded while metadata is still written for successful images; the final summary lists the success count, error count, and failed paths.

## Photo view counts

View counts are stored in Supabase and increment when a photo is opened in the
lightbox or shown in the slideshow. The count shown under each gallery photo is
the total number of recorded displays.

1. In the Supabase SQL Editor, run [`supabase/photo_views.sql`](./supabase/photo_views.sql).
2. Set `SUPABASE_URL` and `SUPABASE_SECRET_KEY` in `.env.local` for local
   development. Keep the secret key private; do not add a `NEXT_PUBLIC_` prefix
   or commit it. The URL and secret key are available in the Supabase project's
   API settings:

   ```env
   SUPABASE_URL=https://<project-ref>.supabase.co
   SUPABASE_SECRET_KEY=<secret-key>
   ```

   Existing projects may use `SUPABASE_SERVICE_ROLE_KEY` with the legacy
   `service_role` JWT key instead.

3. Add both variables to the Vercel project's Environment Variables for the
   environments where the gallery is deployed, then redeploy.

## Learn More

To learn more about Next.js, take a look at the following resources:

- [Next.js Documentation](https://nextjs.org/docs) - learn about Next.js features and API.
- [Learn Next.js](https://nextjs.org/learn) - an interactive Next.js tutorial.

You can check out [the Next.js GitHub repository](https://github.com/vercel/next.js) - your feedback and contributions are welcome!

## Deploy on Vercel

The easiest way to deploy your Next.js app is to use the [Vercel Platform](https://vercel.com/new?utm_medium=default-template&filter=next.js&utm_source=create-next-app&utm_campaign=create-next-app-readme) from the creators of Next.js.

Check out our [Next.js deployment documentation](https://nextjs.org/docs/app/building-your-application/deploying) for more details.
