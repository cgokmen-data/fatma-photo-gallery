"use client";

import Image from "next/image";
import { useEffect, useRef } from "react";
import type { TouchEvent } from "react";
import {
  formatPhotoDate,
  getGalleryAssetUrl,
  type PhotoMetadata,
} from "@/lib/gallery-shared";

type PhotoLightboxProps = {
  photo: PhotoMetadata;
  currentIndex: number;
  totalPhotos: number;
  onClose: () => void;
  onPrevious: () => void;
  onNext: () => void;
};

export default function PhotoLightbox({
  photo,
  currentIndex,
  totalPhotos,
  onClose,
  onPrevious,
  onNext,
}: PhotoLightboxProps) {
  const dialogRef = useRef<HTMLDivElement>(null);
  const closeButtonRef = useRef<HTMLButtonElement>(null);
  const touchStartRef = useRef<{ x: number; y: number } | null>(null);
  const exifItems = [
    { label: "Kamera", value: photo.camera?.trim() || "Bilinmiyor" },
    { label: "Lens", value: photo.lens?.trim() || "Bilinmiyor" },
    { label: "ISO", value: photo.iso ?? "Bilinmiyor" },
    {
      label: "Diyafram",
      value: photo.aperture == null ? "Bilinmiyor" : `f/${photo.aperture}`,
    },
    { label: "Enstantane", value: photo.shutterSpeed || "Bilinmiyor" },
    { label: "Genişlik", value: `${photo.width.toLocaleString("tr-TR")} px` },
    { label: "Yükseklik", value: `${photo.height.toLocaleString("tr-TR")} px` },
  ];

  useEffect(() => {
    const previousOverflow = document.body.style.overflow;
    const previouslyFocused = document.activeElement;
    document.body.style.overflow = "hidden";
    closeButtonRef.current?.focus();

    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        event.preventDefault();
        onClose();
      } else if (event.key === "ArrowLeft") {
        event.preventDefault();
        onPrevious();
      } else if (event.key === "ArrowRight") {
        event.preventDefault();
        onNext();
      } else if (event.key === "Tab") {
        const focusableElements =
          dialogRef.current?.querySelectorAll<HTMLButtonElement>(
            "button:not(:disabled)",
          );
        if (!focusableElements?.length) {
          return;
        }

        const firstElement = focusableElements[0];
        const lastElement = focusableElements[focusableElements.length - 1];
        if (event.shiftKey && document.activeElement === firstElement) {
          event.preventDefault();
          lastElement.focus();
        } else if (!event.shiftKey && document.activeElement === lastElement) {
          event.preventDefault();
          firstElement.focus();
        }
      }
    }

    window.addEventListener("keydown", handleKeyDown);
    return () => {
      window.removeEventListener("keydown", handleKeyDown);
      document.body.style.overflow = previousOverflow;
      if (previouslyFocused instanceof HTMLElement) {
        previouslyFocused.focus();
      }
    };
  }, [onClose, onNext, onPrevious]);

  function handleTouchStart(event: TouchEvent<HTMLDivElement>) {
    if (event.touches.length !== 1) {
      touchStartRef.current = null;
      return;
    }

    const touch = event.touches[0];
    touchStartRef.current = { x: touch.clientX, y: touch.clientY };
  }

  function handleTouchEnd(event: TouchEvent<HTMLDivElement>) {
    const start = touchStartRef.current;
    const touch = event.changedTouches[0];
    touchStartRef.current = null;
    if (!start || !touch) {
      return;
    }

    const deltaX = touch.clientX - start.x;
    const deltaY = touch.clientY - start.y;
    if (Math.abs(deltaX) < 48 || Math.abs(deltaX) < Math.abs(deltaY)) {
      return;
    }

    if (deltaX > 0) {
      onPrevious();
    } else {
      onNext();
    }
  }

  return (
    <div
      ref={dialogRef}
      role="dialog"
      aria-modal="true"
      aria-labelledby="lightbox-title"
      tabIndex={-1}
      className="fixed inset-0 z-50 bg-black/95 text-stone-100 backdrop-blur-sm"
    >
      <div className="flex h-[100dvh] flex-col p-4 sm:p-6">
        <header className="flex shrink-0 items-start justify-between gap-4">
          <div className="min-w-0">
            <p className="mb-2 text-xs uppercase tracking-[0.2em] text-amber-200/75">
              {currentIndex + 1} / {totalPhotos}
            </p>
            <h2
              id="lightbox-title"
              aria-live="polite"
              className="truncate text-lg font-medium sm:text-xl"
            >
              {photo.title}
            </h2>
            <time
              dateTime={photo.dateTaken}
              className="mt-1 block text-sm text-stone-400"
            >
              {formatPhotoDate(photo.dateTaken)}
            </time>
          </div>
          <button
            ref={closeButtonRef}
            type="button"
            onClick={onClose}
            aria-label="Lightbox'ı kapat"
            className="flex size-11 shrink-0 items-center justify-center rounded-full border border-white/15 bg-white/5 text-2xl text-stone-200 transition hover:bg-white/15 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-amber-200"
          >
            <svg
              aria-hidden="true"
              viewBox="0 0 24 24"
              fill="none"
              className="size-5"
            >
              <path
                d="m6 6 12 12M18 6 6 18"
                stroke="currentColor"
                strokeLinecap="round"
                strokeWidth="1.7"
              />
            </svg>
          </button>
        </header>

        <div
          className="relative flex min-h-0 flex-1 touch-pan-y items-center justify-center px-10 py-4 sm:px-16"
          onClick={(event) => {
            if (event.target === event.currentTarget) {
              onClose();
            }
          }}
          onTouchStart={handleTouchStart}
          onTouchEnd={handleTouchEnd}
          onTouchCancel={() => {
            touchStartRef.current = null;
          }}
        >
          {totalPhotos > 1 && (
            <button
              type="button"
              onClick={onPrevious}
              aria-label="Önceki fotoğraf"
              className="absolute left-0 z-10 flex size-11 items-center justify-center rounded-full border border-white/15 bg-black/50 text-stone-100 transition hover:bg-white/15 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-amber-200 sm:left-2 sm:size-12"
            >
              <svg
                aria-hidden="true"
                viewBox="0 0 24 24"
                fill="none"
                className="size-6"
              >
                <path
                  d="m15 18-6-6 6-6"
                  stroke="currentColor"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth="1.7"
                />
              </svg>
            </button>
          )}
          <Image
            src={getGalleryAssetUrl(photo.imagePath)}
            alt={photo.title}
            width={photo.width}
            height={photo.height}
            sizes="100vw"
            className="h-auto max-h-full w-auto max-w-full select-none object-contain"
            draggable={false}
          />
          {totalPhotos > 1 && (
            <button
              type="button"
              onClick={onNext}
              aria-label="Sonraki fotoğraf"
              className="absolute right-0 z-10 flex size-11 items-center justify-center rounded-full border border-white/15 bg-black/50 text-stone-100 transition hover:bg-white/15 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-amber-200 sm:right-2 sm:size-12"
            >
              <svg
                aria-hidden="true"
                viewBox="0 0 24 24"
                fill="none"
                className="size-6"
              >
                <path
                  d="m9 18 6-6-6-6"
                  stroke="currentColor"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth="1.7"
                />
              </svg>
            </button>
          )}
        </div>

        <section
          aria-labelledby="exif-heading"
          className="mx-auto w-full max-w-5xl shrink-0 rounded-2xl border border-white/10 bg-white/[0.04] px-4 py-3"
        >
          <h3
            id="exif-heading"
            className="mb-2 text-xs font-medium uppercase tracking-[0.18em] text-amber-200/75"
          >
            Fotoğraf bilgileri
          </h3>
          <dl className="grid grid-cols-2 gap-x-5 gap-y-2 sm:grid-cols-4">
            {exifItems.map(({ label, value }) => (
              <div key={label} className="min-w-0">
                <dt className="text-xs text-stone-500">{label}</dt>
                <dd
                  className="truncate text-sm text-stone-200"
                  title={String(value)}
                >
                  {value}
                </dd>
              </div>
            ))}
          </dl>
        </section>
      </div>
    </div>
  );
}
