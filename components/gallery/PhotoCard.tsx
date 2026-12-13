import Image from "next/image";
import { formatPhotoDate, type PhotoMetadata } from "@/lib/gallery-shared";

type PhotoCardProps = {
  photo: PhotoMetadata;
  viewCount: number | null;
  viewCountsUnavailable: boolean;
  onSelect: () => void;
};

export default function PhotoCard({
  photo,
  viewCount,
  viewCountsUnavailable,
  onSelect,
}: PhotoCardProps) {
  return (
    <article className="mb-6 break-inside-avoid">
      <button
        type="button"
        onClick={onSelect}
        aria-haspopup="dialog"
        className="group block w-full overflow-hidden rounded-xl border border-white/10 bg-white/[0.03] text-left transition hover:border-amber-100/40 focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-amber-200"
      >
        <Image
          src={photo.thumbnailPath}
          alt={photo.title}
          width={photo.width}
          height={photo.height}
          sizes="(max-width: 639px) 100vw, (max-width: 1023px) 50vw, (max-width: 1279px) 33vw, 25vw"
          className="h-auto w-full transition duration-500 group-hover:scale-[1.02]"
        />
        <span className="block px-4 py-4">
          <span className="block text-base font-medium text-stone-100">
            {photo.title}
          </span>
          <time
            dateTime={photo.dateTaken}
            className="mt-1 block text-sm text-stone-400"
          >
            {formatPhotoDate(photo.dateTaken)}
          </time>
          <span className="mt-2 block text-xs text-stone-500">
            {viewCount === null
              ? viewCountsUnavailable
                ? "Görüntülenme sayısı alınamadı"
                : "Görüntülenme sayısı yükleniyor..."
              : `${new Intl.NumberFormat("tr-TR").format(viewCount)} görüntülenme`}
          </span>
        </span>
      </button>
    </article>
  );
}
