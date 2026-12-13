"use client";

import Image from "next/image";
import { useCallback, useEffect, useRef, useState } from "react";
import { formatPhotoDate, type PhotoMetadata } from "@/lib/gallery-shared";

type PhotoSlideshowProps = {
  photos: PhotoMetadata[];
  onClose: () => void;
  onPhotoView: (photoId: string) => void;
};

export default function PhotoSlideshow({
  photos,
  onClose,
  onPhotoView,
}: PhotoSlideshowProps) {
  const [currentIndex, setCurrentIndex] = useState(0);
  const [isPlaying, setIsPlaying] = useState(true);
  const dialogRef = useRef<HTMLDivElement>(null);
  const closeButtonRef = useRef<HTMLButtonElement>(null);
  const lastViewedPhotoIdRef = useRef<string | null>(null);
  const photo = photos[currentIndex];

  const showPrevious = useCallback(() => {
    setCurrentIndex((current) => (current - 1 + photos.length) % photos.length);
  }, [photos.length]);

  const showNext = useCallback(() => {
    setCurrentIndex((current) => (current + 1) % photos.length);
  }, [photos.length]);

  useEffect(() => {
    if (lastViewedPhotoIdRef.current !== photo.id) {
      lastViewedPhotoIdRef.current = photo.id;
      onPhotoView(photo.id);
    }
  }, [onPhotoView, photo.id]);

  useEffect(() => {
    if (!isPlaying || photos.length < 2) {
      return;
    }

    const intervalId = window.setInterval(showNext, 5000);
    return () => window.clearInterval(intervalId);
  }, [isPlaying, photos.length, showNext]);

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
        showPrevious();
      } else if (event.key === "ArrowRight") {
        event.preventDefault();
        showNext();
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
  }, [onClose, showNext, showPrevious]);

  return (
    <div
      ref={dialogRef}
      role="dialog"
      aria-modal="true"
      aria-labelledby="slideshow-title"
      tabIndex={-1}
      className="fixed inset-0 z-[60] bg-black/95 text-stone-100 backdrop-blur-sm"
    >
      <div className="flex h-[100dvh] flex-col gap-3 p-3 sm:gap-4 sm:p-6">
        <header className="flex shrink-0 items-start justify-between gap-4">
          <div className="min-w-0">
            <p className="text-xs uppercase tracking-[0.2em] text-amber-200/75">
              Slayt Gösterisi
            </p>
            <h2
              id="slideshow-title"
              aria-live="polite"
              className="mt-1 truncate text-lg font-medium sm:text-xl"
            >
              {photo.title}
            </h2>
            <p className="mt-1 text-sm text-stone-400">
              {formatPhotoDate(photo.dateTaken)}
              <span className="mx-2" aria-hidden="true">
                ·
              </span>
              <span aria-live="polite">
                {currentIndex + 1} / {photos.length}
              </span>
            </p>
          </div>
          <button
            ref={closeButtonRef}
            type="button"
            onClick={onClose}
            aria-label="Slayt gösterisini kapat"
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

        <div className="relative flex min-h-0 flex-1 items-center justify-center">
          {photos.length > 1 && (
            <button
              type="button"
              onClick={showPrevious}
              aria-label="Önceki slayt"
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
            key={photo.id}
            src={photo.imagePath}
            alt={photo.title}
            width={photo.width}
            height={photo.height}
            sizes="100vw"
            className="gallery-slideshow-fade h-auto max-h-full w-auto max-w-full select-none object-contain"
            draggable={false}
          />
          {photos.length > 1 && (
            <button
              type="button"
              onClick={showNext}
              aria-label="Sonraki slayt"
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

        <footer className="flex shrink-0 justify-center pb-[calc(env(safe-area-inset-bottom)+0.75rem)]">
          <button
            type="button"
            aria-pressed={isPlaying}
            aria-label={
              isPlaying
                ? "Slayt gösterisini durdur"
                : "Slayt gösterisini oynat"
            }
            onClick={() => setIsPlaying((playing) => !playing)}
            className="min-h-11 rounded-full border border-white/15 bg-white/5 px-6 py-2 text-sm font-medium text-stone-100 transition hover:bg-white/15 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-amber-200"
          >
            {isPlaying ? "Durdur" : "Oynat"}
          </button>
        </footer>
      </div>
    </div>
  );
}
