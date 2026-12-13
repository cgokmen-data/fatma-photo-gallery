import { getGalleryPhotos } from "@/lib/gallery";

const responseHeaders = { "Cache-Control": "no-store, max-age=0" };

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function getSupabaseConfig() {
  const projectUrl = process.env.SUPABASE_URL;
  const secretKey = process.env.SUPABASE_SECRET_KEY;
  const legacyServiceRoleKey = process.env.SUPABASE_SERVICE_ROLE_KEY;
  const apiKey = secretKey ?? legacyServiceRoleKey;
  if (!projectUrl || !apiKey) {
    throw new Error(
      "SUPABASE_URL and SUPABASE_SECRET_KEY must be configured.",
    );
  }

  const url = new URL(projectUrl);
  if (
    url.protocol !== "https:" &&
    url.hostname !== "localhost" &&
    url.hostname !== "127.0.0.1"
  ) {
    throw new Error("SUPABASE_URL must use HTTPS.");
  }

  return {
    url: url.origin,
    apiKey,
    authorizationToken: secretKey ? null : legacyServiceRoleKey,
  };
}

async function supabaseRequest(
  path: string,
  init: RequestInit = {},
): Promise<Response> {
  const { url, apiKey, authorizationToken } = getSupabaseConfig();
  const headers = new Headers(init.headers);
  headers.set("apikey", apiKey);
  if (authorizationToken) {
    headers.set("Authorization", `Bearer ${authorizationToken}`);
  }

  const response = await fetch(`${url}/rest/v1/${path}`, {
    ...init,
    headers,
    cache: "no-store",
  });
  if (!response.ok) {
    const details = await response.text();
    throw new Error(
      `Supabase request failed with status ${response.status}: ${details}`,
    );
  }

  return response;
}

function reportFailure(action: string, error: unknown) {
  console.error(`Unable to ${action} photo view counts:`, error);
  return Response.json(
    { error: "Görüntülenme sayıları şu anda kullanılamıyor." },
    { status: 503, headers: responseHeaders },
  );
}

export async function GET() {
  try {
    const pageSize = 1000;
    const rows: unknown[] = [];
    for (let start = 0; ; start += pageSize) {
      const response = await supabaseRequest(
        "photo_views?select=photo_id,view_count",
        {
          headers: {
            "Range-Unit": "items",
            Range: `${start}-${start + pageSize - 1}`,
          },
        },
      );
      const page: unknown = await response.json();
      if (!Array.isArray(page)) {
        throw new Error("Supabase returned an invalid photo view list.");
      }

      rows.push(...page);
      if (page.length < pageSize) {
        break;
      }
    }

    const counts: Record<string, number> = {};
    for (const row of rows) {
      if (
        !isRecord(row) ||
        typeof row.photo_id !== "string" ||
        typeof row.view_count !== "number" ||
        !Number.isSafeInteger(row.view_count) ||
        row.view_count < 0
      ) {
        throw new Error("Supabase returned an invalid photo view record.");
      }

      counts[row.photo_id] = row.view_count;
    }

    return Response.json({ counts }, { headers: responseHeaders });
  } catch (error) {
    return reportFailure("load", error);
  }
}

export async function POST(request: Request) {
  let body: unknown;
  try {
    body = await request.json();
  } catch {
    return Response.json(
      { error: "Geçersiz istek gövdesi." },
      { status: 400, headers: responseHeaders },
    );
  }

  if (
    !isRecord(body) ||
    typeof body.photoId !== "string" ||
    !/^[a-f0-9]{64}$/.test(body.photoId)
  ) {
    return Response.json(
      { error: "Geçersiz fotoğraf kimliği." },
      { status: 400, headers: responseHeaders },
    );
  }

  try {
    const photos = await getGalleryPhotos();
    if (!photos.some((photo) => photo.id === body.photoId)) {
      return Response.json(
        { error: "Fotoğraf bulunamadı." },
        { status: 404, headers: responseHeaders },
      );
    }

    const response = await supabaseRequest("rpc/increment_photo_view", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ p_photo_id: body.photoId }),
    });
    const count: unknown = await response.json();
    if (
      typeof count !== "number" ||
      !Number.isSafeInteger(count) ||
      count < 1
    ) {
      throw new Error("Supabase returned an invalid updated photo view count.");
    }

    return Response.json({ count }, { headers: responseHeaders });
  } catch (error) {
    return reportFailure("record", error);
  }
}
