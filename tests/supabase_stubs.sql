CREATE SCHEMA auth; CREATE SCHEMA storage;
CREATE TABLE auth.users (id UUID PRIMARY KEY, email TEXT UNIQUE, raw_user_meta_data JSONB DEFAULT '{}');
CREATE FUNCTION auth.uid() RETURNS UUID LANGUAGE sql STABLE AS $$ SELECT NULLIF(current_setting('request.jwt.claim.sub', true), '')::uuid $$;
CREATE TABLE storage.buckets (id TEXT PRIMARY KEY, name TEXT, public BOOLEAN, file_size_limit BIGINT);
CREATE TABLE storage.objects (id UUID DEFAULT gen_random_uuid(), bucket_id TEXT, owner UUID);
