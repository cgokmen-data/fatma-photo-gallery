"use client";

import { useCallback, useMemo, useState } from "react";
import type { PhotoMetadata } from "@/lib/gallery-shared";
import PhotoCard from "./PhotoCard";
import PhotoLightbox from "./PhotoLightbox";

type GalleryClientProps = {
  photos: PhotoMetadata[];
};

type FolderNode = {
  name: string;
  path: string;
  photoCount: number;
  children: FolderNode[];
};

type MutableFolderNode = Omit<FolderNode, "children"> & {
  children: Map<string, MutableFolderNode>;
};

function getFolderSegments(photo: PhotoMetadata): string[] {
  const relativePath = photo.relativePath?.replace(/\\/g, "/");
  if (relativePath) {
    return relativePath.split("/").filter(Boolean).slice(0, -1);
  }

  return photo.album?.trim() ? [photo.album.trim()] : [];
}

function sortFolderNodes(
  folders: Map<string, MutableFolderNode>,
): FolderNode[] {
  return Array.from(folders.values())
    .map(({ children, ...folder }) => ({
      ...folder,
      children: sortFolderNodes(children),
    }))
    .sort((left, right) => left.name.localeCompare(right.name, "tr"));
}

function buildFolderTree(photos: PhotoMetadata[]): FolderNode[] {
  const roots = new Map<string, MutableFolderNode>();

  for (const photo of photos) {
    const folderSegments = getFolderSegments(photo);
    let parentFolders = roots;
    const currentPath: string[] = [];

    for (const segment of folderSegments) {
      currentPath.push(segment);
      let folder = parentFolders.get(segment);
      if (!folder) {
        folder = {
          name: segment,
          path: currentPath.join("/"),
          photoCount: 0,
          children: new Map(),
        };
        parentFolders.set(segment, folder);
      }
      folder.photoCount += 1;
      parentFolders = folder.children;
    }
  }

  return sortFolderNodes(roots);
}

function FolderTreeItem({
  folder,
  selectedFolder,
  expandedFolders,
  onSelect,
  onToggle,
}: {
  folder: FolderNode;
  selectedFolder: string | null;
  expandedFolders: Set<string>;
  onSelect: (path: string) => void;
  onToggle: (path: string) => void;
}) {
  const hasChildren = folder.children.length > 0;
  const isExpanded = expandedFolders.has(folder.path);
  const isSelected = selectedFolder === folder.path;

  return (
    <li>
      <div className="flex items-center gap-1">
        <button
          type="button"
          aria-pressed={isSelected}
          onClick={() => onSelect(folder.path)}
          className={`flex min-w-0 flex-1 items-center justify-between gap-2 rounded-lg px-2 py-2 text-left text-sm transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-amber-200 ${
            isSelected
              ? "bg-amber-100 text-stone-950"
              : "text-stone-300 hover:bg-white/[0.06] hover:text-amber-100"
          }`}
        >
          <span className="truncate">{folder.name}</span>
          <span
            className={`shrink-0 text-xs tabular-nums ${
              isSelected ? "text-stone-700" : "text-stone-500"
            }`}
          >
            {folder.photoCount}
          </span>
        </button>
        {hasChildren && (
          <button
            type="button"
            aria-label={`${isExpanded ? "Daralt" : "Genişlet"} ${folder.name}`}
            aria-expanded={isExpanded}
            onClick={() => onToggle(folder.path)}
            className="flex size-8 shrink-0 items-center justify-center rounded-lg text-stone-400 transition hover:bg-white/[0.06] hover:text-amber-100 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-amber-200"
          >
            <svg
              aria-hidden="true"
              viewBox="0 0 24 24"
              fill="none"
              className={`size-4 transition-transform ${
                isExpanded ? "rotate-90" : ""
              }`}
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
      {hasChildren && isExpanded && (
        <ul className="ml-3 mt-1 space-y-1 border-l border-white/10 pl-2">
          {folder.children.map((child) => (
            <FolderTreeItem
              key={child.path}
              folder={child}
              selectedFolder={selectedFolder}
              expandedFolders={expandedFolders}
              onSelect={onSelect}
              onToggle={onToggle}
            />
          ))}
        </ul>
      )}
    </li>
  );
}

export default function GalleryClient({ photos }: GalleryClientProps) {
  const folderTree = useMemo(() => buildFolderTree(photos), [photos]);
  const [selectedFolder, setSelectedFolder] = useState<string | null>(null);
  const [expandedFolders, setExpandedFolders] = useState<Set<string>>(
    () => new Set(folderTree.map((folder) => folder.path)),
  );
  const [selectedIndex, setSelectedIndex] = useState<number | null>(null);

  const filteredPhotos = useMemo(() => {
    if (selectedFolder === null) {
      return photos;
    }

    return photos.filter((photo) => {
      const photoFolder = getFolderSegments(photo).join("/");
      return (
        photoFolder === selectedFolder ||
        photoFolder.startsWith(`${selectedFolder}/`)
      );
    });
  }, [photos, selectedFolder]);

  const selectFolder = useCallback((path: string | null) => {
    setSelectedFolder(path);
    setSelectedIndex(null);
  }, []);

  const toggleFolder = useCallback((path: string) => {
    setExpandedFolders((current) => {
      const next = new Set(current);
      if (next.has(path)) {
        next.delete(path);
      } else {
        next.add(path);
      }
      return next;
    });
  }, []);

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
      <h2 id="gallery-heading" className="sr-only">
        Fotoğraf galerisi
      </h2>
      <div className="grid gap-8 lg:grid-cols-[16rem_minmax(0,1fr)]">
        <aside className="lg:sticky lg:top-8 lg:self-start">
          <nav
            aria-label="Klasör ağacı"
            className="rounded-2xl border border-white/10 bg-white/[0.03] p-3"
          >
            <p className="px-2 pb-2 text-xs font-medium uppercase tracking-[0.18em] text-stone-500">
              Klasörler
            </p>
            <button
              type="button"
              aria-pressed={selectedFolder === null}
              onClick={() => selectFolder(null)}
              className={`flex w-full items-center justify-between gap-2 rounded-lg px-2 py-2 text-left text-sm font-medium transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-amber-200 ${
                selectedFolder === null
                  ? "bg-amber-100 text-stone-950"
                  : "text-stone-300 hover:bg-white/[0.06] hover:text-amber-100"
              }`}
            >
              <span>Tüm Klasörler</span>
              <span
                className={`text-xs tabular-nums ${
                  selectedFolder === null ? "text-stone-700" : "text-stone-500"
                }`}
              >
                {photos.length}
              </span>
            </button>
            <ul className="mt-2 space-y-1">
              {folderTree.map((folder) => (
                <FolderTreeItem
                  key={folder.path}
                  folder={folder}
                  selectedFolder={selectedFolder}
                  expandedFolders={expandedFolders}
                  onSelect={selectFolder}
                  onToggle={toggleFolder}
                />
              ))}
            </ul>
          </nav>
        </aside>

        <div className="min-w-0">
          <header className="mb-6 flex items-end justify-between gap-4 border-b border-white/10 pb-4">
            <div className="min-w-0">
              <p className="mb-1 text-xs font-medium uppercase tracking-[0.18em] text-stone-500">
                Galeri
              </p>
              <h3 className="truncate text-lg font-medium text-stone-100">
                {selectedFolder ?? "Tüm Klasörler"}
              </h3>
            </div>
            <p className="shrink-0 text-sm text-stone-500">
              {filteredPhotos.length} fotoğraf
            </p>
          </header>
          {filteredPhotos.length === 0 ? (
            <p className="py-16 text-center text-stone-400">
              Bu klasörde fotoğraf yok.
            </p>
          ) : (
            <div className="columns-1 gap-5 sm:columns-2 lg:columns-2 xl:columns-3">
              {filteredPhotos.map((photo, index) => (
                <PhotoCard
                  key={photo.id}
                  photo={photo}
                  onSelect={() => setSelectedIndex(index)}
                />
              ))}
            </div>
          )}
        </div>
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
