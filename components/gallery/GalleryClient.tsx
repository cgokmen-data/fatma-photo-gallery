"use client";

import { useCallback, useState } from "react";
import type { PhotoMetadata } from "@/lib/gallery-shared";
import PhotoCard from "./PhotoCard";
import PhotoLightbox from "./PhotoLightbox";

type GalleryClientProps = {
  photos: PhotoMetadata[];
};

const filterButtonBaseClasses =
  "rounded-full border px-4 py-2 text-sm font-medium transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-amber-200";
const activeFilterClasses = "border-amber-200 bg-amber-100 text-stone-950";
const inactiveFilterClasses =
  "border-white/10 bg-white/[0.03] text-stone-300 hover:border-amber-100/40 hover:text-amber-100";

export default function GalleryClient({ photos }: GalleryClientProps) {
  const [selectedAlbum, setSelectedAlbum] = useState<string | null>(null);
  const [selectedIndex, setSelectedIndex] = useState<number | null>(null);
  const albums = Array.from(
    new Set(
      photos.flatMap((photo) => (photo.album ? [photo.album] : [])),
    ),
  ).sort((left, right) => left.localeCompare(right, "tr"));
  const filterOptions: { label: string; album: string | null }[] = [
    { label: "Tümü", album: null },
    ...albums.map((album) => ({ label: album, album })),
  ];
  const filteredPhotos =
    selectedAlbum === null
      ? photos
      : photos.filter((photo) => photo.album === selectedAlbum);

  const closeLightbox = useCallback(() => {
    setSelectedIndex(null);
  }, []);

  const showPrevious = useCallback(() => {
    setSelectedIndex((current) =>
      current === null
        ? null
        : (current - 1 + filteredPhotos.length) % filteredPhotos.length,
    );
  }, [filteredPhotos.length]);

  const showNext = useCallback(() => {
    setSelectedIndex((current) =>
      current === null ? null : (current + 1) % filteredPhotos.length,
    );
  }, [filteredPhotos.length]);

  const selectedPhoto =
    selectedIndex === null ? null : filteredPhotos[selectedIndex] ?? null;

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
        <p className="text-sm text-stone-500">
          {filteredPhotos.length} fotoğraf
        </p>
      </div>
      <nav
        aria-label="Albüm filtresi"
        className="mb-6 flex flex-wrap gap-2"
      >
        {filterOptions.map(({ label, album }) => {
          const isActive = selectedAlbum === album;
          return (
            <button
              key={album ?? "all"}
              type="button"
              aria-pressed={isActive}
              onClick={() => {
                setSelectedAlbum(album);
                setSelectedIndex(null);
              }}
              className={`${filterButtonBaseClasses} ${
                isActive ? activeFilterClasses : inactiveFilterClasses
              }`}
            >
              {label}
            </button>
          );
        })}
      </nav>
      <div className="columns-1 gap-5 sm:columns-2 lg:columns-3 xl:columns-4">
        {filteredPhotos.map((photo, index) => (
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
          totalPhotos={filteredPhotos.length}
          onClose={closeLightbox}
          onPrevious={showPrevious}
          onNext={showNext}
        />
      )}
    </section>
  );
}
