-- Transcription of the provided Dinara+ Supabase schema (same names, types, constraints, policies).
CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE TYPE public.app_role AS ENUM ('buyer','factory','supplier','oem_client','admin');
CREATE TYPE public.account_status AS ENUM ('active','pending_verification','suspended');
CREATE TYPE public.verification_status AS ENUM ('pending','approved','rejected','needs_revision');
CREATE TYPE public.listing_kind AS ENUM ('finished_product','raw_material');
CREATE TYPE public.sale_mode AS ENUM ('all','b2b_only','samples_retail');
CREATE TYPE public.rfq_status AS ENUM ('draft','open','quoted','awarded','closed','cancelled');
CREATE TYPE public.quote_status AS ENUM ('submitted','negotiating','accepted','rejected','expired');
CREATE TYPE public.order_status AS ENUM ('pending_payment','in_production','quality_check','awaiting_shipment','shipped','delivered','cancelled');
CREATE TYPE public.thread_status AS ENUM ('open','negotiating','preliminary_agreement','converted_to_po','closed');
CREATE TYPE public.storage_bucket_kind AS ENUM ('public_catalog','private_docs');

CREATE TABLE public.sectors (id UUID PRIMARY KEY DEFAULT gen_random_uuid(), slug TEXT NOT NULL UNIQUE, name_ar TEXT NOT NULL, name_en TEXT,
 is_active BOOLEAN NOT NULL DEFAULT TRUE, created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW());
CREATE TABLE public.profiles (id UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE, full_name TEXT NOT NULL, email TEXT, phone TEXT,
 role public.app_role NOT NULL DEFAULT 'buyer', account_status public.account_status NOT NULL DEFAULT 'active', preferred_locale TEXT NOT NULL DEFAULT 'ar',
 created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW());
CREATE TABLE public.organizations (id UUID PRIMARY KEY DEFAULT gen_random_uuid(), owner_user_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE RESTRICT,
 name_ar TEXT NOT NULL, name_en TEXT, org_type public.app_role NOT NULL DEFAULT 'factory', country_code CHAR(2) NOT NULL DEFAULT 'EG', currency_code CHAR(3) NOT NULL DEFAULT 'EGP',
 governorate TEXT NOT NULL, industrial_zone TEXT, address TEXT, phone TEXT, email TEXT, commercial_registry TEXT, industrial_registry TEXT,
 iso_certifications JSONB NOT NULL DEFAULT '[]'::jsonb, monthly_capacity_text TEXT, moq_summary TEXT, lead_time_summary TEXT, about_ar TEXT,
 is_verified BOOLEAN NOT NULL DEFAULT FALSE, is_featured BOOLEAN NOT NULL DEFAULT FALSE, created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW());
CREATE TABLE public.organization_members (id UUID PRIMARY KEY DEFAULT gen_random_uuid(), organization_id UUID NOT NULL REFERENCES public.organizations(id) ON DELETE CASCADE,
 user_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE, member_role TEXT NOT NULL DEFAULT 'member', created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), UNIQUE (organization_id, user_id));
CREATE TABLE public.storage_assets (id UUID PRIMARY KEY DEFAULT gen_random_uuid(), owner_user_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE RESTRICT,
 organization_id UUID REFERENCES public.organizations(id) ON DELETE SET NULL, bucket_kind public.storage_bucket_kind NOT NULL, bucket_name TEXT NOT NULL, object_path TEXT NOT NULL UNIQUE,
 original_filename TEXT NOT NULL, mime_type TEXT NOT NULL, file_size_bytes BIGINT NOT NULL CHECK (file_size_bytes > 0 AND file_size_bytes <= 26214400),
 is_confidential BOOLEAN NOT NULL DEFAULT TRUE, created_at TIMESTAMPTZ NOT NULL DEFAULT NOW());
CREATE TABLE public.factory_verifications (id UUID PRIMARY KEY DEFAULT gen_random_uuid(), organization_id UUID NOT NULL REFERENCES public.organizations(id) ON DELETE CASCADE,
 submitted_by UUID NOT NULL REFERENCES public.profiles(id) ON DELETE RESTRICT, status public.verification_status NOT NULL DEFAULT 'pending', document_asset_ids UUID[] NOT NULL DEFAULT '{}',
 reviewer_id UUID REFERENCES public.profiles(id) ON DELETE SET NULL, review_notes TEXT, submitted_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), reviewed_at TIMESTAMPTZ,
 created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW());
CREATE TABLE public.factory_machines (id UUID PRIMARY KEY DEFAULT gen_random_uuid(), organization_id UUID NOT NULL REFERENCES public.organizations(id) ON DELETE CASCADE,
 name_ar TEXT NOT NULL, machine_type TEXT NOT NULL, specs_ar TEXT, quantity INTEGER NOT NULL DEFAULT 1 CHECK (quantity > 0),
 created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW());
CREATE TABLE public.listings (id UUID PRIMARY KEY DEFAULT gen_random_uuid(), organization_id UUID NOT NULL REFERENCES public.organizations(id) ON DELETE CASCADE,
 sector_id UUID NOT NULL REFERENCES public.sectors(id) ON DELETE RESTRICT, listing_kind public.listing_kind NOT NULL DEFAULT 'finished_product', sku TEXT, title_ar TEXT NOT NULL, description_ar TEXT,
 sale_mode public.sale_mode NOT NULL DEFAULT 'b2b_only', unit TEXT NOT NULL DEFAULT 'unit', moq NUMERIC(14,2) NOT NULL DEFAULT 1 CHECK (moq > 0), available_qty NUMERIC(14,2), indicative_price NUMERIC(14,2),
 currency_code CHAR(3) NOT NULL DEFAULT 'EGP', lead_time_days_min INTEGER CHECK (lead_time_days_min IS NULL OR lead_time_days_min >= 0),
 lead_time_days_max INTEGER CHECK (lead_time_days_max IS NULL OR lead_time_days_max >= lead_time_days_min), technical_specs JSONB NOT NULL DEFAULT '{}'::jsonb,
 is_ready_to_ship BOOLEAN NOT NULL DEFAULT FALSE, is_featured BOOLEAN NOT NULL DEFAULT FALSE, is_active BOOLEAN NOT NULL DEFAULT TRUE,
 created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW());
CREATE TABLE public.listing_price_tiers (id UUID PRIMARY KEY DEFAULT gen_random_uuid(), listing_id UUID NOT NULL REFERENCES public.listings(id) ON DELETE CASCADE,
 min_qty NUMERIC(14,2) NOT NULL CHECK (min_qty > 0), max_qty NUMERIC(14,2), unit_price NUMERIC(14,2) CHECK (unit_price IS NULL OR unit_price >= 0),
 is_quote_required BOOLEAN NOT NULL DEFAULT FALSE, created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), CHECK (max_qty IS NULL OR max_qty >= min_qty));
CREATE TABLE public.listing_media (id UUID PRIMARY KEY DEFAULT gen_random_uuid(), listing_id UUID NOT NULL REFERENCES public.listings(id) ON DELETE CASCADE,
 asset_id UUID NOT NULL REFERENCES public.storage_assets(id) ON DELETE CASCADE, sort_order INTEGER NOT NULL DEFAULT 0, is_primary BOOLEAN NOT NULL DEFAULT FALSE, created_at TIMESTAMPTZ NOT NULL DEFAULT NOW());
CREATE TABLE public.rfqs (id UUID PRIMARY KEY DEFAULT gen_random_uuid(), rfq_code TEXT NOT NULL UNIQUE, buyer_user_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE RESTRICT,
 buyer_org_id UUID REFERENCES public.organizations(id) ON DELETE SET NULL, sector_id UUID NOT NULL REFERENCES public.sectors(id) ON DELETE RESTRICT, title_ar TEXT NOT NULL,
 quantity NUMERIC(14,2) NOT NULL CHECK (quantity > 0), unit TEXT NOT NULL, specs_ar TEXT NOT NULL, preferred_supplier_type TEXT NOT NULL DEFAULT 'direct_factory',
 delivery_governorate TEXT NOT NULL, expected_delivery_date DATE, closing_date DATE, nda_required BOOLEAN NOT NULL DEFAULT TRUE, attachment_asset_ids UUID[] NOT NULL DEFAULT '{}',
 status public.rfq_status NOT NULL DEFAULT 'open', created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW());
CREATE TABLE public.rfq_quotes (id UUID PRIMARY KEY DEFAULT gen_random_uuid(), rfq_id UUID NOT NULL REFERENCES public.rfqs(id) ON DELETE CASCADE,
 supplier_org_id UUID NOT NULL REFERENCES public.organizations(id) ON DELETE RESTRICT, unit_price NUMERIC(14,2) NOT NULL CHECK (unit_price >= 0),
 total_price NUMERIC(14,2) NOT NULL CHECK (total_price >= 0), currency_code CHAR(3) NOT NULL DEFAULT 'EGP', available_qty NUMERIC(14,2) NOT NULL CHECK (available_qty > 0),
 lead_time_days INTEGER NOT NULL CHECK (lead_time_days > 0), payment_terms TEXT NOT NULL, notes TEXT, status public.quote_status NOT NULL DEFAULT 'submitted',
 created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), UNIQUE (rfq_id, supplier_org_id));
CREATE TABLE public.oem_requests (id UUID PRIMARY KEY DEFAULT gen_random_uuid(), request_code TEXT NOT NULL UNIQUE, requester_user_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE RESTRICT,
 requester_org_id UUID REFERENCES public.organizations(id) ON DELETE SET NULL, sector_id UUID NOT NULL REFERENCES public.sectors(id) ON DELETE RESTRICT, product_name_ar TEXT NOT NULL,
 technical_specs_ar TEXT NOT NULL, quantity NUMERIC(14,2) NOT NULL CHECK (quantity > 0), unit TEXT NOT NULL DEFAULT 'unit', expected_delivery_date DATE, required_materials_ar TEXT NOT NULL,
 prototype_required BOOLEAN NOT NULL DEFAULT FALSE, nda_required BOOLEAN NOT NULL DEFAULT TRUE, custom_branding BOOLEAN NOT NULL DEFAULT FALSE, lab_qc_required BOOLEAN NOT NULL DEFAULT FALSE,
 target_budget NUMERIC(14,2), currency_code CHAR(3) NOT NULL DEFAULT 'EGP', attachment_asset_ids UUID[] NOT NULL DEFAULT '{}', status public.rfq_status NOT NULL DEFAULT 'open',
 created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW());
CREATE TABLE public.oem_factory_matches (id UUID PRIMARY KEY DEFAULT gen_random_uuid(), oem_request_id UUID NOT NULL REFERENCES public.oem_requests(id) ON DELETE CASCADE,
 factory_org_id UUID NOT NULL REFERENCES public.organizations(id) ON DELETE CASCADE, match_score NUMERIC(5,2) NOT NULL CHECK (match_score >= 0 AND match_score <= 100),
 match_summary_ar TEXT, estimated_days_min INTEGER, estimated_days_max INTEGER, created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), UNIQUE (oem_request_id, factory_org_id));
CREATE TABLE public.production_capacities (id UUID PRIMARY KEY DEFAULT gen_random_uuid(), organization_id UUID NOT NULL REFERENCES public.organizations(id) ON DELETE CASCADE,
 machine_id UUID REFERENCES public.factory_machines(id) ON DELETE SET NULL, sector_id UUID NOT NULL REFERENCES public.sectors(id) ON DELETE RESTRICT, line_name_ar TEXT NOT NULL,
 machine_summary_ar TEXT NOT NULL, capacity_value NUMERIC(14,2) NOT NULL CHECK (capacity_value > 0), capacity_unit TEXT NOT NULL, available_from DATE NOT NULL, available_to DATE NOT NULL,
 notes_ar TEXT, is_active BOOLEAN NOT NULL DEFAULT TRUE, created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), CHECK (available_to >= available_from));
CREATE TABLE public.capacity_bookings (id UUID PRIMARY KEY DEFAULT gen_random_uuid(), capacity_id UUID NOT NULL REFERENCES public.production_capacities(id) ON DELETE CASCADE,
 requester_user_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE RESTRICT, requester_org_id UUID REFERENCES public.organizations(id) ON DELETE SET NULL,
 requested_hours_or_qty NUMERIC(14,2) NOT NULL CHECK (requested_hours_or_qty > 0), start_date DATE NOT NULL, end_date DATE NOT NULL, notes TEXT,
 status TEXT NOT NULL DEFAULT 'pending', created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), CHECK (end_date >= start_date));
CREATE TABLE public.scrap_listings (id UUID PRIMARY KEY DEFAULT gen_random_uuid(), organization_id UUID NOT NULL REFERENCES public.organizations(id) ON DELETE CASCADE,
 waste_category TEXT NOT NULL, title_ar TEXT NOT NULL, specs_ar TEXT NOT NULL, available_qty NUMERIC(14,2) NOT NULL CHECK (available_qty > 0), unit TEXT NOT NULL DEFAULT 'ton',
 price_per_unit NUMERIC(14,2), currency_code CHAR(3) NOT NULL DEFAULT 'EGP', is_negotiable BOOLEAN NOT NULL DEFAULT FALSE, is_lab_verified BOOLEAN NOT NULL DEFAULT FALSE,
 governorate TEXT NOT NULL, is_active BOOLEAN NOT NULL DEFAULT TRUE, created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW());
CREATE TABLE public.scrap_orders (id UUID PRIMARY KEY DEFAULT gen_random_uuid(), scrap_listing_id UUID NOT NULL REFERENCES public.scrap_listings(id) ON DELETE RESTRICT,
 buyer_user_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE RESTRICT, buyer_org_id UUID REFERENCES public.organizations(id) ON DELETE SET NULL,
 quantity NUMERIC(14,2) NOT NULL CHECK (quantity > 0), offered_price_per_unit NUMERIC(14,2), status TEXT NOT NULL DEFAULT 'requested', created_at TIMESTAMPTZ NOT NULL DEFAULT NOW());
CREATE TABLE public.negotiation_threads (id UUID PRIMARY KEY DEFAULT gen_random_uuid(), rfq_id UUID REFERENCES public.rfqs(id) ON DELETE SET NULL,
 quote_id UUID REFERENCES public.rfq_quotes(id) ON DELETE SET NULL, buyer_org_id UUID NOT NULL REFERENCES public.organizations(id) ON DELETE RESTRICT,
 supplier_org_id UUID NOT NULL REFERENCES public.organizations(id) ON DELETE RESTRICT, subject_ar TEXT NOT NULL, agreed_amount NUMERIC(14,2), agreed_qty NUMERIC(14,2),
 agreed_unit TEXT, agreed_lead_time_days INTEGER, payment_terms TEXT, currency_code CHAR(3) NOT NULL DEFAULT 'EGP', status public.thread_status NOT NULL DEFAULT 'open',
 created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW());
CREATE TABLE public.negotiation_messages (id UUID PRIMARY KEY DEFAULT gen_random_uuid(), thread_id UUID NOT NULL REFERENCES public.negotiation_threads(id) ON DELETE CASCADE,
 sender_user_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE RESTRICT, sender_org_id UUID REFERENCES public.organizations(id) ON DELETE SET NULL,
 body TEXT NOT NULL, attachment_asset_ids UUID[] NOT NULL DEFAULT '{}', created_at TIMESTAMPTZ NOT NULL DEFAULT NOW());
CREATE TABLE public.orders (id UUID PRIMARY KEY DEFAULT gen_random_uuid(), order_code TEXT NOT NULL UNIQUE, buyer_org_id UUID NOT NULL REFERENCES public.organizations(id) ON DELETE RESTRICT,
 supplier_org_id UUID NOT NULL REFERENCES public.organizations(id) ON DELETE RESTRICT, quote_id UUID REFERENCES public.rfq_quotes(id) ON DELETE SET NULL,
 thread_id UUID REFERENCES public.negotiation_threads(id) ON DELETE SET NULL, item_summary_ar TEXT NOT NULL, quantity NUMERIC(14,2) NOT NULL CHECK (quantity > 0), unit TEXT NOT NULL,
 total_amount NUMERIC(14,2) NOT NULL CHECK (total_amount >= 0), currency_code CHAR(3) NOT NULL DEFAULT 'EGP', status public.order_status NOT NULL DEFAULT 'pending_payment',
 created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW());
CREATE TABLE public.notifications (id UUID PRIMARY KEY DEFAULT gen_random_uuid(), recipient_user_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
 organization_id UUID REFERENCES public.organizations(id) ON DELETE CASCADE, category TEXT NOT NULL, title_ar TEXT NOT NULL, body_ar TEXT,
 is_read BOOLEAN NOT NULL DEFAULT FALSE, created_at TIMESTAMPTZ NOT NULL DEFAULT NOW());
CREATE TABLE public.audit_logs (id UUID PRIMARY KEY DEFAULT gen_random_uuid(), actor_user_id UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
 action TEXT NOT NULL, entity_type TEXT NOT NULL, entity_id UUID, metadata JSONB NOT NULL DEFAULT '{}'::jsonb, created_at TIMESTAMPTZ NOT NULL DEFAULT NOW());

CREATE INDEX idx_organizations_verified_featured ON public.organizations (is_verified, is_featured);
CREATE INDEX idx_organizations_governorate ON public.organizations (governorate);
CREATE INDEX idx_org_members_user ON public.organization_members (user_id);
CREATE INDEX idx_listings_sector_kind_active ON public.listings (sector_id, listing_kind, is_active);
CREATE INDEX idx_listings_org ON public.listings (organization_id);
CREATE INDEX idx_rfqs_buyer_status ON public.rfqs (buyer_user_id, status);
CREATE INDEX idx_rfq_quotes_rfq ON public.rfq_quotes (rfq_id, status);
CREATE INDEX idx_oem_requests_requester ON public.oem_requests (requester_user_id, status);
CREATE INDEX idx_capacities_dates ON public.production_capacities (available_from, available_to) WHERE is_active = TRUE;
CREATE INDEX idx_scrap_category_gov ON public.scrap_listings (waste_category, governorate) WHERE is_active = TRUE;
CREATE INDEX idx_threads_orgs ON public.negotiation_threads (buyer_org_id, supplier_org_id, status);
CREATE INDEX idx_messages_thread_created ON public.negotiation_messages (thread_id, created_at);
CREATE INDEX idx_orders_buyer_supplier ON public.orders (buyer_org_id, supplier_org_id, status);
CREATE INDEX idx_verifications_status ON public.factory_verifications (status, submitted_at DESC);
CREATE INDEX idx_notifications_user_unread ON public.notifications (recipient_user_id, is_read, created_at DESC);

CREATE OR REPLACE FUNCTION public.set_updated_at() RETURNS TRIGGER LANGUAGE plpgsql AS $$ BEGIN NEW.updated_at = NOW(); RETURN NEW; END; $$;
DO $$ DECLARE tbl TEXT; BEGIN
 FOREACH tbl IN ARRAY ARRAY['sectors','profiles','organizations','factory_verifications','factory_machines','listings','rfqs','rfq_quotes','oem_requests','production_capacities','scrap_listings','negotiation_threads','orders'] LOOP
  EXECUTE format('CREATE TRIGGER trg_%I_updated_at BEFORE UPDATE ON public.%I FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();', tbl, tbl);
 END LOOP; END $$;

CREATE OR REPLACE FUNCTION public.is_admin() RETURNS BOOLEAN LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
 SELECT EXISTS (SELECT 1 FROM public.profiles WHERE id = auth.uid() AND role = 'admin' AND account_status = 'active'); $$;
CREATE OR REPLACE FUNCTION public.is_org_member(org_id UUID) RETURNS BOOLEAN LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
 SELECT EXISTS (SELECT 1 FROM public.organizations o WHERE o.id = org_id AND o.owner_user_id = auth.uid())
 OR EXISTS (SELECT 1 FROM public.organization_members m WHERE m.organization_id = org_id AND m.user_id = auth.uid()); $$;
CREATE OR REPLACE FUNCTION public.handle_new_auth_user() RETURNS TRIGGER LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
BEGIN
 INSERT INTO public.profiles (id, full_name, email, role) VALUES (NEW.id,
  COALESCE(NEW.raw_user_meta_data->>'full_name', split_part(COALESCE(NEW.email,''),'@',1)), NEW.email,
  COALESCE(NULLIF(NEW.raw_user_meta_data->>'role','')::public.app_role,'buyer')) ON CONFLICT (id) DO NOTHING;
 RETURN NEW;
END; $$;
CREATE TRIGGER on_auth_user_created AFTER INSERT ON auth.users FOR EACH ROW EXECUTE FUNCTION public.handle_new_auth_user();

DO $$ DECLARE t TEXT; BEGIN FOR t IN SELECT tablename FROM pg_tables WHERE schemaname='public' AND tablename <> 'alembic_version' LOOP
 EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', t); END LOOP; END $$;

CREATE POLICY sectors_public_read ON public.sectors FOR SELECT USING (is_active = TRUE OR public.is_admin());
CREATE POLICY sectors_admin_write ON public.sectors FOR ALL USING (public.is_admin()) WITH CHECK (public.is_admin());
CREATE POLICY profiles_self_or_admin_select ON public.profiles FOR SELECT USING (id = auth.uid() OR public.is_admin());
CREATE POLICY profiles_self_update ON public.profiles FOR UPDATE USING (id = auth.uid() OR public.is_admin()) WITH CHECK (id = auth.uid() OR public.is_admin());
CREATE POLICY orgs_public_read ON public.organizations FOR SELECT USING (TRUE);
CREATE POLICY orgs_owner_insert ON public.organizations FOR INSERT WITH CHECK (owner_user_id = auth.uid());
CREATE POLICY orgs_member_update ON public.organizations FOR UPDATE USING (public.is_org_member(id) OR public.is_admin()) WITH CHECK (public.is_org_member(id) OR public.is_admin());
CREATE POLICY org_members_select ON public.organization_members FOR SELECT USING (user_id = auth.uid() OR public.is_org_member(organization_id) OR public.is_admin());
CREATE POLICY org_members_manage ON public.organization_members FOR ALL USING (public.is_org_member(organization_id) OR public.is_admin()) WITH CHECK (public.is_org_member(organization_id) OR public.is_admin());
CREATE POLICY assets_owner_or_admin_select ON public.storage_assets FOR SELECT USING (owner_user_id = auth.uid() OR (organization_id IS NOT NULL AND public.is_org_member(organization_id)) OR public.is_admin());
CREATE POLICY assets_owner_insert ON public.storage_assets FOR INSERT WITH CHECK (owner_user_id = auth.uid());
CREATE POLICY verifications_read ON public.factory_verifications FOR SELECT USING (submitted_by = auth.uid() OR public.is_org_member(organization_id) OR public.is_admin());
CREATE POLICY verifications_insert ON public.factory_verifications FOR INSERT WITH CHECK (submitted_by = auth.uid() AND public.is_org_member(organization_id));
CREATE POLICY verifications_admin_update ON public.factory_verifications FOR UPDATE USING (public.is_admin()) WITH CHECK (public.is_admin());
CREATE POLICY machines_public_read ON public.factory_machines FOR SELECT USING (TRUE);
CREATE POLICY machines_org_write ON public.factory_machines FOR ALL USING (public.is_org_member(organization_id) OR public.is_admin()) WITH CHECK (public.is_org_member(organization_id) OR public.is_admin());
CREATE POLICY listings_public_read ON public.listings FOR SELECT USING (is_active = TRUE OR public.is_org_member(organization_id) OR public.is_admin());
CREATE POLICY listings_org_write ON public.listings FOR ALL USING (public.is_org_member(organization_id) OR public.is_admin()) WITH CHECK (public.is_org_member(organization_id) OR public.is_admin());
CREATE POLICY tiers_public_read ON public.listing_price_tiers FOR SELECT USING (TRUE);
CREATE POLICY tiers_org_write ON public.listing_price_tiers FOR ALL USING (EXISTS (SELECT 1 FROM public.listings l WHERE l.id = listing_id AND (public.is_org_member(l.organization_id) OR public.is_admin())));
CREATE POLICY media_public_read ON public.listing_media FOR SELECT USING (TRUE);
CREATE POLICY media_org_write ON public.listing_media FOR ALL USING (EXISTS (SELECT 1 FROM public.listings l WHERE l.id = listing_id AND (public.is_org_member(l.organization_id) OR public.is_admin())));
CREATE POLICY rfqs_select ON public.rfqs FOR SELECT USING (buyer_user_id = auth.uid() OR (buyer_org_id IS NOT NULL AND public.is_org_member(buyer_org_id)) OR status = 'open' OR public.is_admin());
CREATE POLICY rfqs_insert ON public.rfqs FOR INSERT WITH CHECK (buyer_user_id = auth.uid());
CREATE POLICY rfqs_update ON public.rfqs FOR UPDATE USING (buyer_user_id = auth.uid() OR public.is_admin());
CREATE POLICY quotes_select ON public.rfq_quotes FOR SELECT USING (public.is_org_member(supplier_org_id) OR EXISTS (SELECT 1 FROM public.rfqs r WHERE r.id = rfq_id AND (r.buyer_user_id = auth.uid() OR (r.buyer_org_id IS NOT NULL AND public.is_org_member(r.buyer_org_id)))) OR public.is_admin());
CREATE POLICY quotes_insert ON public.rfq_quotes FOR INSERT WITH CHECK (public.is_org_member(supplier_org_id));
CREATE POLICY oem_select ON public.oem_requests FOR SELECT USING (requester_user_id = auth.uid() OR (requester_org_id IS NOT NULL AND public.is_org_member(requester_org_id)) OR public.is_admin());
CREATE POLICY oem_insert ON public.oem_requests FOR INSERT WITH CHECK (requester_user_id = auth.uid());
CREATE POLICY oem_matches_select ON public.oem_factory_matches FOR SELECT USING (public.is_org_member(factory_org_id) OR EXISTS (SELECT 1 FROM public.oem_requests o WHERE o.id = oem_request_id AND o.requester_user_id = auth.uid()) OR public.is_admin());
CREATE POLICY capacities_public_read ON public.production_capacities FOR SELECT USING (is_active = TRUE OR public.is_org_member(organization_id) OR public.is_admin());
CREATE POLICY capacities_org_write ON public.production_capacities FOR ALL USING (public.is_org_member(organization_id) OR public.is_admin()) WITH CHECK (public.is_org_member(organization_id) OR public.is_admin());
CREATE POLICY bookings_select ON public.capacity_bookings FOR SELECT USING (requester_user_id = auth.uid() OR EXISTS (SELECT 1 FROM public.production_capacities c WHERE c.id = capacity_id AND public.is_org_member(c.organization_id)) OR public.is_admin());
CREATE POLICY bookings_insert ON public.capacity_bookings FOR INSERT WITH CHECK (requester_user_id = auth.uid());
CREATE POLICY scrap_public_read ON public.scrap_listings FOR SELECT USING (is_active = TRUE OR public.is_org_member(organization_id) OR public.is_admin());
CREATE POLICY scrap_org_write ON public.scrap_listings FOR ALL USING (public.is_org_member(organization_id) OR public.is_admin()) WITH CHECK (public.is_org_member(organization_id) OR public.is_admin());
CREATE POLICY scrap_orders_select ON public.scrap_orders FOR SELECT USING (buyer_user_id = auth.uid() OR EXISTS (SELECT 1 FROM public.scrap_listings s WHERE s.id = scrap_listing_id AND public.is_org_member(s.organization_id)) OR public.is_admin());
CREATE POLICY scrap_orders_insert ON public.scrap_orders FOR INSERT WITH CHECK (buyer_user_id = auth.uid());
CREATE POLICY threads_select ON public.negotiation_threads FOR SELECT USING (public.is_org_member(buyer_org_id) OR public.is_org_member(supplier_org_id) OR public.is_admin());
CREATE POLICY threads_insert ON public.negotiation_threads FOR INSERT WITH CHECK (public.is_org_member(buyer_org_id) OR public.is_org_member(supplier_org_id));
CREATE POLICY threads_update ON public.negotiation_threads FOR UPDATE USING (public.is_org_member(buyer_org_id) OR public.is_org_member(supplier_org_id) OR public.is_admin());
CREATE POLICY messages_select ON public.negotiation_messages FOR SELECT USING (EXISTS (SELECT 1 FROM public.negotiation_threads t WHERE t.id = thread_id AND (public.is_org_member(t.buyer_org_id) OR public.is_org_member(t.supplier_org_id) OR public.is_admin())));
CREATE POLICY messages_insert ON public.negotiation_messages FOR INSERT WITH CHECK (sender_user_id = auth.uid() AND EXISTS (SELECT 1 FROM public.negotiation_threads t WHERE t.id = thread_id AND (public.is_org_member(t.buyer_org_id) OR public.is_org_member(t.supplier_org_id))));
CREATE POLICY orders_select ON public.orders FOR SELECT USING (public.is_org_member(buyer_org_id) OR public.is_org_member(supplier_org_id) OR public.is_admin());
CREATE POLICY notifications_select ON public.notifications FOR SELECT USING (recipient_user_id = auth.uid() OR public.is_admin());
CREATE POLICY notifications_update ON public.notifications FOR UPDATE USING (recipient_user_id = auth.uid()) WITH CHECK (recipient_user_id = auth.uid());
CREATE POLICY audit_admin_only ON public.audit_logs FOR SELECT USING (public.is_admin());

INSERT INTO storage.buckets (id, name, public, file_size_limit) VALUES ('public-catalog','public-catalog',TRUE,10485760), ('private-docs','private-docs',FALSE,26214400) ON CONFLICT (id) DO NOTHING;
CREATE POLICY storage_public_catalog_read ON storage.objects FOR SELECT USING (bucket_id = 'public-catalog');
CREATE POLICY storage_private_docs_owner_or_admin ON storage.objects FOR SELECT USING (bucket_id = 'private-docs' AND (owner = auth.uid() OR public.is_admin()));
CREATE POLICY storage_private_docs_insert ON storage.objects FOR INSERT WITH CHECK (bucket_id = 'private-docs' AND owner = auth.uid());
