CREATE TABLE IF NOT EXISTS public.photo_views (
  photo_id text PRIMARY KEY,
  view_count integer NOT NULL DEFAULT 0 CHECK (view_count >= 0),
  updated_at timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE public.photo_views ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE public.photo_views FROM PUBLIC, anon, authenticated;
GRANT SELECT ON TABLE public.photo_views TO service_role;

CREATE OR REPLACE FUNCTION public.increment_photo_view(p_photo_id text)
RETURNS integer
LANGUAGE sql
SECURITY DEFINER
SET search_path = ''
AS $$
  INSERT INTO public.photo_views AS current_views (photo_id, view_count)
  VALUES (p_photo_id, 1)
  ON CONFLICT (photo_id)
  DO UPDATE SET
    view_count = current_views.view_count + 1,
    updated_at = now()
  RETURNING current_views.view_count;
$$;

REVOKE ALL ON FUNCTION public.increment_photo_view(text)
  FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.increment_photo_view(text) TO service_role;
