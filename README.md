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

Copy `sync/config.local.example.json` to `sync/config.local.json` and set `source_folder` to the local OneDrive-synced photo folder. To publish images to Cloudflare R2, set `r2_account_id`, `r2_access_key_id`, and `r2_secret_access_key`; `r2_account_id` accepts either the account ID or the full `https://<account-id>.r2.cloudflarestorage.com` endpoint. The bucket defaults to `fatma-photo-gallery`. Set `r2_public_url` to the bucket's public development URL and copy the same URL into `.env.local` as `NEXT_PUBLIC_R2_PUBLIC_URL`. Keep credentials only in the ignored `sync/config.local.json`; `.env.example` is a safe template. With R2 credentials unset, the processor keeps writing images locally as before.

```powershell
python -m sync.sync
```

The processor writes WebP images and thumbnails to R2 when configured, otherwise to the local gallery; `public/gallery/metadata.json` remains local in both modes. The ignored `sync/.sync_cache.json` stores source size/modification time, extracted metadata, and generated WebP checksums so unchanged files can skip image decoding and conversion. R2 objects are inventoried with paginated listings rather than per-file `head_object` requests. Use `python -m sync.sync --rebuild-cache` to ignore and regenerate the cache. R2 uploads use immutable cache headers, skip unchanged objects by size and ETag, and remove stale `images/` and `thumbnails/` keys only after a fully successful processing run. Cleanup is skipped when any source image fails. An existing but empty source folder in R2 mode is treated as an intentional removal of all photos and clears those two managed prefixes; a missing source folder always stops the sync. Each new metadata entry includes `album` (the source file's parent folder) and `relativePath` (the path relative to the configured source folder, using forward slashes). Both fields are optional when reading older metadata. If a photo has no usable EXIF capture date, its file modification time is recorded in UTC. Failed images are logged and excluded while metadata is still written for successful images; the final summary lists the success count, error count, and failed paths.

Photo tags combine EXIF/IPTC/XMP keywords, every source-relative folder name, and optional rules in `sync/tags.json`. The rules map source-relative folder paths (or individual folder names) and source-relative file paths (or filenames) to a string or list of strings:

```json
{
  "by_folder": {
    "en güzel 2025/Ülkeler/Fas": ["Afrika"]
  },
  "by_file": {
    "en güzel 2025/Ülkeler/Fas/desert.jpg": ["Favori"]
  }
}
```

Generated metadata has a `photos` array with per-photo `tags` and a unique, Turkish-alphabetically sorted top-level `tags` list. If the rules file is missing, the sync creates an empty `by_folder`/`by_file` template.

## Learn More

To learn more about Next.js, take a look at the following resources:

- [Next.js Documentation](https://nextjs.org/docs) - learn about Next.js features and API.
- [Learn Next.js](https://nextjs.org/learn) - an interactive Next.js tutorial.

You can check out [the Next.js GitHub repository](https://github.com/vercel/next.js) - your feedback and contributions are welcome!

## Deploy on Vercel

The easiest way to deploy your Next.js app is to use the [Vercel Platform](https://vercel.com/new?utm_medium=default-template&filter=next.js&utm_source=create-next-app&utm_campaign=create-next-app-readme) from the creators of Next.js.

Check out our [Next.js deployment documentation](https://nextjs.org/docs/app/building-your-application/deploying) for more details.
