import { Suspense } from "react";
import GalleryGrid from "@/components/gallery/GalleryGrid";

export default function Home() {
  return (
    <main className="min-h-screen bg-[#10100f] px-5 py-12 text-stone-100 sm:px-8 sm:py-16 lg:px-12">
      <header className="mx-auto mb-10 max-w-7xl border-b border-white/10 pb-8 sm:mb-12">
        <p className="mb-4 text-xs font-medium uppercase tracking-[0.35em] text-amber-200/75">
          Fotoğraf portfolyosu
        </p>
        <h1 className="text-4xl font-light tracking-tight sm:text-6xl">
          Fatma <span className="font-medium text-amber-100">Photo Gallery</span>
        </h1>
      </header>
      <Suspense
        fallback={
          <p className="py-16 text-center text-stone-400" role="status">
            Galeri yükleniyor...
          </p>
        }
      >
        <GalleryGrid />
      </Suspense>
    </main>
  );
}
