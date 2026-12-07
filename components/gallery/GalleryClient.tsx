"use client";

import { useCallback, useState } from "react";
import type { PhotoMetadata } from "@/lib/gallery-shared";
import PhotoCard from "./PhotoCard";
import PhotoLightbox from "./PhotoLightbox";

type GalleryClientProps = {
  photos: PhotoMetadata[];
};

export default function GalleryClient({ photos }: GalleryClientProps) {
  const [selectedIndex, setSelectedIndex] = useState<number | null>(null);

  const closeLightbox = useCallback(() => {
    setSelectedIndex(null);
  }, []);

  const showPrevious = useCallback(() => {
    setSelectedIndex((current) =>
      current === null ? null : (current - 1 + photos.length) % photos.length,
    );
  }, [photos.length]);

  const showNext = useCallback(() => {
    setSelectedIndex((current) =>
      current === null ? null : (current + 1) % photos.length,
    );
  }, [photos.length]);

  const selectedPhoto =
    selectedIndex === null ? null : photos[selectedIndex] ?? null;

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
        {photos.map((photo, index) => (
          <PhotoCard
            key={photo.id}
            photo={photo}
            onSelect={() => setSelectedIndex(index)}
          />
        ))}
      </div>
      {selectedPhoto && selectedIndex !== null && (
        <PhotoLightbox
          photo={selectedPhoto}
          currentIndex={selectedIndex}
          totalPhotos={photos.length}
          onClose={closeLightbox}
          onPrevious={showPrevious}
          onNext={showNext}
        />
      )}
    </section>
  );
}
