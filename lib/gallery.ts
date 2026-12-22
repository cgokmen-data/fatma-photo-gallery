import { readFile } from "node:fs/promises";
import path from "node:path";
import type { PhotoMetadata } from "./gallery-shared";

export type { PhotoMetadata } from "./gallery-shared";

type PhotoMetadataInput = Omit<PhotoMetadata, "tags"> & {
  tags?: string[];
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isTagList(value: unknown): value is string[] {
  return (
    Array.isArray(value) &&
    value.every((tag) => typeof tag === "string" && tag.trim().length > 0) &&
    new Set(value).size === value.length
  );
}

function isGalleryPath(value: unknown, folder: string): value is string {
  return (
    typeof value === "string" &&
    value.startsWith(`${folder}/`) &&
    !value.includes("\\") &&
    value.split("/").every((segment) => segment !== "." && segment !== "..")
  );
}

function isSourceRelativePath(value: unknown): value is string {
  return (
    typeof value === "string" &&
    value.length > 0 &&
    !value.startsWith("/") &&
    !value.includes("\\") &&
    value
      .split("/")
      .every((segment) => segment.length > 0 && segment !== "." && segment !== "..")
  );
}

function isPhotoMetadata(value: unknown): value is PhotoMetadataInput {
  if (!isRecord(value)) {
    return false;
  }

  const optionalString = (key: string) =>
    !(key in value) || value[key] === null || typeof value[key] === "string";
  const optionalPositiveInteger = (key: string) =>
    !(key in value) ||
    value[key] === null ||
    (typeof value[key] === "number" &&
      Number.isInteger(value[key]) &&
      value[key] > 0);
  const optionalPositiveNumber = (key: string) =>
    !(key in value) ||
    value[key] === null ||
    (typeof value[key] === "number" &&
      Number.isFinite(value[key]) &&
      value[key] > 0);

  return (
    typeof value.id === "string" &&
    value.id.length > 0 &&
    typeof value.filename === "string" &&
    value.filename.length > 0 &&
    (!("album" in value) || typeof value.album === "string") &&
    (!("relativePath" in value) || isSourceRelativePath(value.relativePath)) &&
    typeof value.title === "string" &&
    value.title.length > 0 &&
    typeof value.dateTaken === "string" &&
    !Number.isNaN(Date.parse(value.dateTaken)) &&
    typeof value.width === "number" &&
    Number.isInteger(value.width) &&
    value.width > 0 &&
    typeof value.height === "number" &&
    Number.isInteger(value.height) &&
    value.height > 0 &&
    optionalString("camera") &&
    optionalString("lens") &&
    optionalPositiveInteger("iso") &&
    optionalPositiveNumber("aperture") &&
    optionalString("shutterSpeed") &&
    (!("tags" in value) || isTagList(value.tags)) &&
    isGalleryPath(value.imagePath, "/gallery/images") &&
    isGalleryPath(value.thumbnailPath, "/gallery/thumbnails")
  );
}

export async function getGalleryPhotos(): Promise<PhotoMetadata[]> {
  const metadataPath = path.join(
    process.cwd(),
    "public",
    "gallery",
    "metadata.json",
  );
  const metadata = JSON.parse(await readFile(metadataPath, "utf8")) as unknown;

  let photoEntries: unknown[];
  if (Array.isArray(metadata)) {
    photoEntries = metadata;
  } else if (
    isRecord(metadata) &&
    Array.isArray(metadata.photos) &&
    isTagList(metadata.tags)
  ) {
    photoEntries = metadata.photos;
  } else {
    throw new Error(
      `Gallery metadata must be an array or a photos/tags manifest: ${metadataPath}`,
    );
  }

  const photos: PhotoMetadata[] = [];
  const ids = new Set<string>();

  for (const [index, item] of photoEntries.entries()) {
    if (!isPhotoMetadata(item)) {
      throw new Error(`Invalid photo metadata at index ${index}: ${metadataPath}`);
    }
    if (ids.has(item.id)) {
      throw new Error(`Duplicate photo id "${item.id}" in ${metadataPath}`);
    }

    ids.add(item.id);
    photos.push({ ...item, tags: item.tags ?? [] });
  }

  return photos;
}
