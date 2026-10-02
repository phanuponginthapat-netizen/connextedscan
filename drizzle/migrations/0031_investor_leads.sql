CREATE TABLE public.investor_leads (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  full_name text NOT NULL CHECK (char_length(full_name) BETWEEN 1 AND 120),
  organization text CHECK (organization IS NULL OR char_length(organization) <= 160),
  email text NOT NULL CHECK (char_length(email) BETWEEN 3 AND 200),
  phone text CHECK (phone IS NULL OR char_length(phone) <= 40),
  interest text NOT NULL DEFAULT 'invest' CHECK (interest IN ('invest','sponsor','pilot','partner','other')),
  message text CHECK (message IS NULL OR char_length(message) <= 2000),
  status text NOT NULL DEFAULT 'new' CHECK (status IN ('new','contacted','closed')),
  created_at timestamptz NOT NULL DEFAULT now()
);
GRANT INSERT ON public.investor_leads TO anon, authenticated;
GRANT SELECT, UPDATE, DELETE ON public.investor_leads TO authenticated;
GRANT ALL ON public.investor_leads TO service_role;
ALTER TABLE public.investor_leads ENABLE ROW LEVEL SECURITY;
CREATE POLICY "anyone submit lead" ON public.investor_leads FOR INSERT TO anon, authenticated WITH CHECK (status = 'new');
CREATE POLICY "admin read leads" ON public.investor_leads FOR SELECT TO authenticated USING (public.has_role(auth.uid(),'admin'));
CREATE POLICY "admin update leads" ON public.investor_leads FOR UPDATE TO authenticated USING (public.has_role(auth.uid(),'admin')) WITH CHECK (public.has_role(auth.uid(),'admin'));
CREATE POLICY "admin delete leads" ON public.investor_leads FOR DELETE TO authenticated USING (public.has_role(auth.uid(),'admin'));