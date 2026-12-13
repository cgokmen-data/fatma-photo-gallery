"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { PhotoMetadata } from "@/lib/gallery-shared";
import PhotoCard from "./PhotoCard";
import PhotoLightbox from "./PhotoLightbox";
import PhotoSlideshow from "./PhotoSlideshow";

type GalleryClientProps = {
  photos: PhotoMetadata[];
};

const filterButtonBaseClasses =
  "rounded-full border px-4 py-2 text-sm font-medium transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-amber-200";
const activeFilterClasses = "border-amber-200 bg-amber-100 text-stone-950";
const inactiveFilterClasses =
  "border-white/10 bg-white/[0.03] text-stone-300 hover:border-amber-100/40 hover:text-amber-100";

function pickRandomPhotos(
  photos: PhotoMetadata[],
  count: number,
): PhotoMetadata[] {
  const shuffled = [...photos];
  const selectionSize = Math.min(count, shuffled.length);

  for (let index = 0; index < selectionSize; index += 1) {
    const swapIndex =
      index + Math.floor(Math.random() * (shuffled.length - index));
    [shuffled[index], shuffled[swapIndex]] = [
      shuffled[swapIndex],
      shuffled[index],
    ];
  }

  return shuffled.slice(0, selectionSize);
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

export default function GalleryClient({ photos }: GalleryClientProps) {
  const [selectedAlbum, setSelectedAlbum] = useState<string | null>(null);
  const [selectedIndex, setSelectedIndex] = useState<number | null>(null);
  const selectedIndexRef = useRef<number | null>(null);
  const [slideshowPhotos, setSlideshowPhotos] = useState<
    PhotoMetadata[] | null
  >(null);
  const [photoViewCounts, setPhotoViewCounts] = useState<
    Record<string, number> | null
  >(null);
  const [viewCountsUnavailable, setViewCountsUnavailable] = useState(false);
  const albums = Array.from(
    new Set(
      photos.flatMap((photo) => (photo.album ? [photo.album] : [])),
    ),
  ).sort((left, right) => left.localeCompare(right, "tr"));
  const filterOptions: { label: string; album: string | null }[] = [
    { label: "Tümü", album: null },
    ...albums.map((album) => ({ label: album, album })),
  ];
  const filteredPhotos = useMemo(
    () =>
      selectedAlbum === null
        ? photos
        : photos.filter((photo) => photo.album === selectedAlbum),
    [photos, selectedAlbum],
  );

  useEffect(() => {
    let isActive = true;

    async function loadPhotoViewCounts() {
      try {
        const response = await fetch("/api/photo-views", {
          cache: "no-store",
        });
        if (!response.ok) {
          throw new Error(`Photo view request failed: ${response.status}`);
        }

        const payload: unknown = await response.json();
        if (!isRecord(payload) || !isRecord(payload.counts)) {
          throw new Error("Photo view response has an invalid shape.");
        }

        const counts: Record<string, number> = {};
        for (const [photoId, count] of Object.entries(payload.counts)) {
          if (
            typeof count !== "number" ||
            !Number.isSafeInteger(count) ||
            count < 0
          ) {
            throw new Error("Photo view response contains an invalid count.");
          }
          counts[photoId] = count;
        }

        if (isActive) {
          setPhotoViewCounts((current) => {
            const merged = { ...counts };
            for (const [photoId, count] of Object.entries(current ?? {})) {
              merged[photoId] = Math.max(merged[photoId] ?? 0, count);
            }
            return merged;
          });
        }
      } catch (error) {
        console.error("Unable to load photo view counts:", error);
        if (isActive) {
          setViewCountsUnavailable(true);
        }
      }
    }

    void loadPhotoViewCounts();
    return () => {
      isActive = false;
    };
  }, []);

  const recordPhotoView = useCallback(async (photoId: string) => {
    try {
      const response = await fetch("/api/photo-views", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ photoId }),
      });
      if (!response.ok) {
        throw new Error(`Photo view request failed: ${response.status}`);
      }

      const payload: unknown = await response.json();
      if (
        !isRecord(payload) ||
        typeof payload.count !== "number" ||
        !Number.isSafeInteger(payload.count) ||
        payload.count < 1
      ) {
        throw new Error("Photo view response has an invalid count.");
      }

      const count = payload.count;
      setPhotoViewCounts((current) => ({
        ...current,
        [photoId]: Math.max(current?.[photoId] ?? 0, count),
      }));
    } catch (error) {
      console.error("Unable to record photo view:", error);
      setViewCountsUnavailable(true);
    }
  }, []);

  const closeLightbox = useCallback(() => {
    selectedIndexRef.current = null;
    setSelectedIndex(null);
  }, []);

  const closeSlideshow = useCallback(() => {
    setSlideshowPhotos(null);
  }, []);

  const showPrevious = useCallback(() => {
    const current = selectedIndexRef.current;
    if (current === null || filteredPhotos.length === 0) {
      return;
    }

    const nextIndex =
      (current - 1 + filteredPhotos.length) % filteredPhotos.length;
    selectedIndexRef.current = nextIndex;
    setSelectedIndex(nextIndex);
    void recordPhotoView(filteredPhotos[nextIndex].id);
  }, [filteredPhotos, recordPhotoView]);

  const showNext = useCallback(() => {
    const current = selectedIndexRef.current;
    if (current === null || filteredPhotos.length === 0) {
      return;
    }

    const nextIndex = (current + 1) % filteredPhotos.length;
    selectedIndexRef.current = nextIndex;
    setSelectedIndex(nextIndex);
    void recordPhotoView(filteredPhotos[nextIndex].id);
  }, [filteredPhotos, recordPhotoView]);

  const selectedPhoto =
    selectedIndex === null ? null : filteredPhotos[selectedIndex] ?? null;

  function startSlideshow() {
    setSlideshowPhotos(pickRandomPhotos(filteredPhotos, 20));
    selectedIndexRef.current = null;
    setSelectedIndex(null);
  }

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
      <div className="mb-6 flex flex-col gap-3 border-b border-white/10 pb-4 sm:flex-row sm:items-end sm:justify-between">
        <h2
          id="gallery-heading"
          className="text-sm font-medium uppercase tracking-[0.2em] text-stone-300"
        >
          Galeri
        </h2>
        <div className="flex items-center justify-between gap-4 sm:justify-end">
          <p className="text-sm text-stone-500">
            {filteredPhotos.length} fotoğraf
          </p>
          <button
            type="button"
            onClick={startSlideshow}
            disabled={filteredPhotos.length === 0}
            className="rounded-full bg-amber-100 px-4 py-2 text-sm font-medium text-stone-950 transition hover:bg-amber-200 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-amber-200 disabled:cursor-not-allowed disabled:opacity-50"
          >
            Slayt Gösterisi
          </button>
        </div>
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
                selectedIndexRef.current = null;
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
      {viewCountsUnavailable && (
        <p className="mb-4 text-sm text-amber-200" role="status">
          Görüntülenme sayıları şu anda alınamıyor.
        </p>
      )}
      <div className="columns-1 gap-5 sm:columns-2 lg:columns-3 xl:columns-4">
        {filteredPhotos.map((photo, index) => (
          <PhotoCard
            key={photo.id}
            photo={photo}
            viewCount={photoViewCounts?.[photo.id] ?? null}
            viewCountsUnavailable={viewCountsUnavailable}
            onSelect={() => {
              selectedIndexRef.current = index;
              setSelectedIndex(index);
              void recordPhotoView(photo.id);
            }}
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
      {slideshowPhotos && slideshowPhotos.length > 0 && (
        <PhotoSlideshow
          photos={slideshowPhotos}
          onClose={closeSlideshow}
          onPhotoView={recordPhotoView}
        />
      )}
    </section>
  );
}
