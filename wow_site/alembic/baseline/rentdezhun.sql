-- rentdezhun 的 listing_enrichments（專案只同步這一張）。
--
-- 由 PROD 產生，勿手改；schema 有變動時重新產生：
--   pg_dump -d wow --schema-only --schema=rentdezhun --no-owner --no-privileges
--
-- 產出後移除檔頭的 SET／SELECT set_config 區塊、CREATE SCHEMA 與
-- \restrict／\unrestrict（psql meta-command，psycopg 不認）。
-- 本檔由 migration 以單次 exec_driver_sql 執行。

--
-- Name: listing_enrichments; Type: TABLE; Schema: rentdezhun; Owner: -
--

CREATE TABLE rentdezhun.listing_enrichments (
    source_listing_id bigint NOT NULL,
    rental_type text DEFAULT 'unknown'::text NOT NULL,
    gender_restriction text DEFAULT 'unknown'::text NOT NULL,
    rent_subsidy_status text DEFAULT 'unknown'::text NOT NULL,
    household_registration_status text DEFAULT 'unknown'::text NOT NULL,
    tax_reporting_status text DEFAULT 'unknown'::text NOT NULL,
    monthly_management_fee integer,
    monthly_fixed_parking_fee integer,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT listing_enrichments_gender_restriction_check CHECK ((gender_restriction = ANY (ARRAY['unrestricted'::text, 'women_only'::text, 'men_only'::text, 'unknown'::text]))),
    CONSTRAINT listing_enrichments_household_registration_status_check CHECK ((household_registration_status = ANY (ARRAY['allowed'::text, 'disallowed'::text, 'unknown'::text]))),
    CONSTRAINT listing_enrichments_monthly_fixed_parking_fee_check CHECK (((monthly_fixed_parking_fee IS NULL) OR (monthly_fixed_parking_fee >= 0))),
    CONSTRAINT listing_enrichments_monthly_management_fee_check CHECK (((monthly_management_fee IS NULL) OR (monthly_management_fee >= 0))),
    CONSTRAINT listing_enrichments_rent_subsidy_status_check CHECK ((rent_subsidy_status = ANY (ARRAY['allowed'::text, 'disallowed'::text, 'unknown'::text]))),
    CONSTRAINT listing_enrichments_rental_type_check CHECK ((rental_type = ANY (ARRAY['whole_residence'::text, 'independent_suite'::text, 'subdivided_suite'::text, 'room'::text, 'unknown'::text]))),
    CONSTRAINT listing_enrichments_tax_reporting_status_check CHECK ((tax_reporting_status = ANY (ARRAY['allowed'::text, 'disallowed'::text, 'unknown'::text])))
);


--
-- Name: listing_enrichments listing_enrichments_pkey; Type: CONSTRAINT; Schema: rentdezhun; Owner: -
--

ALTER TABLE ONLY rentdezhun.listing_enrichments
    ADD CONSTRAINT listing_enrichments_pkey PRIMARY KEY (source_listing_id);


--
-- Name: listing_enrichments listing_enrichments_source_listing_id_fkey; Type: FK CONSTRAINT; Schema: rentdezhun; Owner: -
--

ALTER TABLE ONLY rentdezhun.listing_enrichments
    ADD CONSTRAINT listing_enrichments_source_listing_id_fkey FOREIGN KEY (source_listing_id) REFERENCES lateterm.source_listings(id) ON DELETE RESTRICT;
