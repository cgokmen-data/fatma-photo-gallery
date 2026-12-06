import { connection } from "next/server";
import { getGalleryPhotos } from "@/lib/gallery";
import PhotoCard from "./PhotoCard";

export default async function GalleryGrid() {
  await connection();
  const photos = await getGalleryPhotos();

  if (photos.length === 0) {
    return (
      <section
        aria-labelledby="gallery-heading"
        className="mx-auto w-full max-w-7xl"
      >
        <h2 id="gallery-heading" className="sr-only">
          Fotoğraf galerisi
        </h2>
        <p className="py-16 text-center text-stone-400">
          Henüz galeride fotoğraf yok.
        </p>
      </section>
    );
  }

  return (
    <section
      aria-labelledby="gallery-heading"
      className="mx-auto w-full max-w-7xl"
    >
      <div className="mb-6 flex items-end justify-between border-b border-white/10 pb-4">
        <h2
          id="gallery-heading"
          className="text-sm font-medium uppercase tracking-[0.2em] text-stone-300"
        >
          Galeri
        </h2>
        <p className="text-sm text-stone-500">{photos.length} fotoğraf</p>
      </div>
      <div className="columns-1 gap-5 sm:columns-2 lg:columns-3 xl:columns-4">
        {photos.map((photo) => (
          <PhotoCard key={photo.id} photo={photo} />
        ))}
      </div>
    </section>
  );
}
