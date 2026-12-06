import Image from "next/image";
import type { PhotoMetadata } from "@/lib/gallery";

type PhotoCardProps = {
  photo: PhotoMetadata;
};

function formatDateTaken(dateTaken: string): string {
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

export default function PhotoCard({ photo }: PhotoCardProps) {
  return (
    <article className="mb-6 break-inside-avoid overflow-hidden rounded-xl border border-white/10 bg-white/[0.03]">
      <Image
        src={photo.thumbnailPath}
        alt={photo.title}
        width={photo.width}
        height={photo.height}
        sizes="(max-width: 639px) 100vw, (max-width: 1023px) 50vw, (max-width: 1279px) 33vw, 25vw"
        className="h-auto w-full"
      />
      <div className="px-4 py-4">
        <h2 className="text-base font-medium text-stone-100">{photo.title}</h2>
        <time
          dateTime={photo.dateTaken}
          className="mt-1 block text-sm text-stone-400"
        >
          {formatDateTaken(photo.dateTaken)}
        </time>
      </div>
    </article>
  );
}
