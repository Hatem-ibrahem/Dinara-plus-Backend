-- SECURITY: signup metadata must never be able to create an admin
CREATE OR REPLACE FUNCTION public.handle_new_auth_user() RETURNS TRIGGER LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
DECLARE r TEXT := NEW.raw_user_meta_data->>'role';
BEGIN
 IF r IS NULL OR r NOT IN ('buyer','factory','supplier','oem_client') THEN r := 'buyer'; END IF;
 INSERT INTO public.profiles (id, full_name, email, role) VALUES (NEW.id,
  COALESCE(NEW.raw_user_meta_data->>'full_name', split_part(COALESCE(NEW.email,''),'@',1)), NEW.email, r::public.app_role)
 ON CONFLICT (id) DO NOTHING;
 RETURN NEW;
END; $$;

-- SECURITY: RLS "update own row" must not allow changing privileged columns through PostgREST.
-- auth.uid() is NULL for direct/backend connections, which are authorised in the API instead.
CREATE OR REPLACE FUNCTION public.protect_profile_columns() RETURNS TRIGGER LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
BEGIN
 IF auth.uid() IS NOT NULL AND NOT public.is_admin() THEN NEW.role := OLD.role; NEW.account_status := OLD.account_status; END IF;
 RETURN NEW;
END; $$;
CREATE TRIGGER trg_protect_profile BEFORE UPDATE ON public.profiles FOR EACH ROW EXECUTE FUNCTION public.protect_profile_columns();

CREATE OR REPLACE FUNCTION public.protect_org_columns() RETURNS TRIGGER LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
BEGIN
 IF auth.uid() IS NOT NULL AND NOT public.is_admin() THEN
  IF TG_OP = 'INSERT' THEN NEW.is_verified := FALSE; NEW.is_featured := FALSE;
  ELSE NEW.is_verified := OLD.is_verified; NEW.is_featured := OLD.is_featured; NEW.owner_user_id := OLD.owner_user_id; END IF;
 END IF;
 RETURN NEW;
END; $$;
CREATE TRIGGER trg_protect_org BEFORE INSERT OR UPDATE ON public.organizations FOR EACH ROW EXECUTE FUNCTION public.protect_org_columns();

DROP POLICY IF EXISTS org_members_manage ON public.organization_members;
CREATE POLICY org_members_manage ON public.organization_members FOR ALL
 USING (EXISTS (SELECT 1 FROM public.organizations o WHERE o.id = organization_id AND o.owner_user_id = auth.uid()) OR public.is_admin())
 WITH CHECK (EXISTS (SELECT 1 FROM public.organizations o WHERE o.id = organization_id AND o.owner_user_id = auth.uid()) OR public.is_admin());
-- SECURITY: NDA-protected RFQs must not be readable by everyone
DROP POLICY IF EXISTS rfqs_select ON public.rfqs;
CREATE POLICY rfqs_select ON public.rfqs FOR SELECT USING (buyer_user_id = auth.uid() OR (buyer_org_id IS NOT NULL AND public.is_org_member(buyer_org_id)) OR (status = 'open' AND NOT nda_required) OR public.is_admin());

ALTER TABLE public.organizations
 ADD COLUMN IF NOT EXISTS sector_id UUID REFERENCES public.sectors(id) ON DELETE SET NULL,
 ADD COLUMN IF NOT EXISTS working_hours_ar TEXT,
 ADD COLUMN IF NOT EXISTS cover_asset_id UUID REFERENCES public.storage_assets(id) ON DELETE SET NULL,
 ADD COLUMN IF NOT EXISTS activities JSONB NOT NULL DEFAULT '[]'::jsonb,
 ADD COLUMN IF NOT EXISTS response_time_hours INTEGER;
ALTER TABLE public.oem_requests ADD COLUMN IF NOT EXISTS additional_notes_ar TEXT;

CREATE TABLE IF NOT EXISTS public.thread_reads (thread_id UUID NOT NULL REFERENCES public.negotiation_threads(id) ON DELETE CASCADE,
 user_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE, last_read_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), PRIMARY KEY (thread_id, user_id));
CREATE TABLE IF NOT EXISTS public.support_requests (id UUID PRIMARY KEY DEFAULT gen_random_uuid(), topic TEXT NOT NULL, name TEXT NOT NULL, email TEXT NOT NULL,
 phone TEXT, message TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'new', created_at TIMESTAMPTZ NOT NULL DEFAULT NOW());
CREATE TABLE IF NOT EXISTS public.api_rate_limits (key TEXT PRIMARY KEY, window_start TIMESTAMPTZ NOT NULL, count INTEGER NOT NULL);
ALTER TABLE public.thread_reads ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.support_requests ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.api_rate_limits ENABLE ROW LEVEL SECURITY;
CREATE SEQUENCE IF NOT EXISTS public.rfq_code_seq START 1000;
CREATE SEQUENCE IF NOT EXISTS public.order_code_seq START 1000;

INSERT INTO public.sectors (slug, name_ar, name_en) VALUES
 ('plastics','البلاستيك والتغليف','Plastics & Packaging'), ('textile','الغزل والنسيج','Textiles'), ('food','الصناعات الغذائية','Food Industries'),
 ('metals','المعادن والتشكيل','Metals & Forming'), ('furniture','الأثاث والخشب','Furniture & Wood'), ('chemicals','الكيماويات','Chemicals'),
 ('packaging','مستلزمات التعبئة','Packaging Supplies'), ('engineering','الصناعات الهندسية','Engineering Industries')
ON CONFLICT (slug) DO NOTHING;
ALTER TABLE public.alembic_version ENABLE ROW LEVEL SECURITY;
