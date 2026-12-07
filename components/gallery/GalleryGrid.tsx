import { connection } from "next/server";
import { getGalleryPhotos } from "@/lib/gallery";
import GalleryClient from "./GalleryClient";

export default async function GalleryGrid() {
  await connection();
  const photos = await getGalleryPhotos();

  return <GalleryClient photos={photos} />;
}
