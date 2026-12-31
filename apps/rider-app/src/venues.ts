import { useEffect, useState } from "react";
import type { HotVenue, VenuePhoto } from "@goan/mobile";
import { api } from "@/api";

const PHOTOS = new Map<string, VenuePhoto>();

export function useVenuePhoto(v: HotVenue | null): { photo: VenuePhoto | null; broken: () => void } {
  const [photo, setPhoto] = useState<VenuePhoto | null>(null);
  const source = v ? `${v.id}:${v.google_photo}` : "";
  useEffect(() => {
    if (!v) return setPhoto(null);
    if (v.photo_url || !v.google) return setPhoto(v.photo_url ? { url: v.photo_url, credit: "" } : null);
    const seen = PHOTOS.get(source);
    if (seen) return setPhoto(seen);
    setPhoto(null);
    let gone = false;
    api.get<VenuePhoto>(`/places/hot/${v.id}/photo`).then((p) => { PHOTOS.set(source, p); if (!gone) setPhoto(p); }).catch(() => undefined);
    return () => { gone = true; };
  }, [v]);
  return { photo, broken: () => { PHOTOS.delete(source); setPhoto(null); } };
}
