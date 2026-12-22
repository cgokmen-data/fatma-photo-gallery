export type PhotoMetadata = {
  id: string;
  filename: string;
  album?: string;
  relativePath?: string;
  title: string;
  dateTaken: string;
  width: number;
  height: number;
  camera?: string | null;
  lens?: string | null;
  iso?: number | null;
  aperture?: number | null;
  shutterSpeed?: string | null;
  tags: string[];
  imagePath: string;
  thumbnailPath: string;
};

export function getGalleryAssetUrl(path: string): string {
  const publicUrl = process.env.NEXT_PUBLIC_R2_PUBLIC_URL?.replace(/\/+$/, "");
  if (!publicUrl) {
    return path;
  }

  const objectKey = path.replace(/^\/gallery\//, "");
  return `${publicUrl}/${objectKey}`;
}

export function formatPhotoDate(dateTaken: string): string {
  const date = new Date(dateTaken);
  if (Number.isNaN(date.getTime())) {
    return "Tarih bilinmiyor";
  }

  return new Intl.DateTimeFormat("tr-TR", {
    day: "numeric",
    month: "long",
    timeZone: "UTC",
    year: "numeric",
  }).format(date);
}
