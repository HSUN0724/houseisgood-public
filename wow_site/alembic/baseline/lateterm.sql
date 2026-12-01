-- lateterm 的 6 張應用表（PostGIS 建立的 spatial_ref_sys／view／composite type 不在內）。
--
-- 由 PROD 產生，勿手改；schema 有變動時重新產生：
--   pg_dump -d wow --schema-only --schema=lateterm --no-owner --no-privileges
--
-- 產出後移除檔頭的 SET／SELECT set_config 區塊、CREATE SCHEMA 與
-- \restrict／\unrestrict（psql meta-command，psycopg 不認）。
-- 本檔由 migration 以單次 exec_driver_sql 執行。

--
-- Name: geocoding_cache; Type: TABLE; Schema: lateterm; Owner: -
--

CREATE TABLE lateterm.geocoding_cache (
    id bigint NOT NULL,
    provider character varying(30) NOT NULL,
    query_address text NOT NULL,
    latitude double precision,
    longitude double precision,
    matched_address text,
    "precision" character varying(30),
    status character varying(20) NOT NULL,
    created_at timestamp with time zone DEFAULT now(),
    updated_at timestamp with time zone DEFAULT now()
);


--
-- Name: geocoding_cache_id_seq; Type: SEQUENCE; Schema: lateterm; Owner: -
--

CREATE SEQUENCE lateterm.geocoding_cache_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: geocoding_cache_id_seq; Type: SEQUENCE OWNED BY; Schema: lateterm; Owner: -
--

ALTER SEQUENCE lateterm.geocoding_cache_id_seq OWNED BY lateterm.geocoding_cache.id;


--
-- Name: listing; Type: TABLE; Schema: lateterm; Owner: -
--

CREATE TABLE lateterm.listing (
    id bigint NOT NULL,
    title text,
    source_url text NOT NULL,
    rent integer,
    identity_text text,
    sqm_text text,
    floor_text text,
    full_address text,
    transportation_text text[],
    activity_text text[],
    education_text text[],
    facility_text text[],
    pet_text text,
    cook_text text,
    rental_period text,
    description text,
    upload_text text,
    upload_date date,
    crawled_time timestamp with time zone,
    kind integer,
    source text,
    images text[],
    fk_source_listing_id bigint CONSTRAINT "listing_FK_source_listing_id_not_null" NOT NULL,
    pattern_text text,
    latitude double precision,
    longitude double precision,
    geocode_status character varying(20),
    geocode_source character varying(30),
    geocode_precision character varying(30),
    deposit text,
    management_fee text,
    water_fee text,
    electricity_fee text,
    rent_includes text,
    service_fee text,
    parking_fee text
);


--
-- Name: listing_id_seq; Type: SEQUENCE; Schema: lateterm; Owner: -
--

CREATE SEQUENCE lateterm.listing_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: listing_id_seq; Type: SEQUENCE OWNED BY; Schema: lateterm; Owner: -
--

ALTER SEQUENCE lateterm.listing_id_seq OWNED BY lateterm.listing.id;


--
-- Name: ml_listing_features; Type: TABLE; Schema: lateterm; Owner: -
--

CREATE TABLE lateterm.ml_listing_features (
    id bigint NOT NULL,
    source_listing_fk bigint NOT NULL,
    kind smallint,
    layout_type character varying(30),
    bedrooms smallint,
    living_rooms smallint,
    bathrooms smallint,
    rent integer,
    area_ping double precision,
    rent_per_ping double precision,
    allow_student boolean,
    allow_worker boolean,
    allow_family boolean,
    floor_type character varying(30),
    current_floor_start smallint,
    current_floor_end smallint,
    total_floor smallint,
    floor_ratio double precision,
    is_basement boolean,
    is_rooftop_addition boolean,
    is_whole_building boolean,
    district character varying(30),
    road character varying(100),
    nearest_mrt_distance_m integer,
    nearest_bus_distance_m integer,
    has_mrt boolean,
    mrt_distance_bucket character varying(20),
    shopping_center_count smallint,
    restaurant_count smallint,
    elementary_school_count smallint,
    middle_school_count smallint,
    college_count smallint,
    nearest_elementary_school_distance_m integer,
    nearest_middle_school_distance_m integer,
    nearest_college_distance_m integer,
    has_refrigerator boolean,
    has_washing_machine boolean,
    has_tv boolean,
    has_air_conditioner boolean,
    has_water_heater boolean,
    has_bed boolean,
    has_wardrobe boolean,
    has_cable boolean,
    has_internet boolean,
    has_gas boolean,
    has_sofa boolean,
    has_table boolean,
    has_balcony boolean,
    has_elevator boolean,
    has_parking boolean,
    facility_score smallint,
    balcony_count smallint,
    pet_allowed boolean,
    cooking_allowed boolean,
    rental_period_months smallint,
    upload_date date
);


--
-- Name: ml_listing_features_id_seq; Type: SEQUENCE; Schema: lateterm; Owner: -
--

CREATE SEQUENCE lateterm.ml_listing_features_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: ml_listing_features_id_seq; Type: SEQUENCE OWNED BY; Schema: lateterm; Owner: -
--

ALTER SEQUENCE lateterm.ml_listing_features_id_seq OWNED BY lateterm.ml_listing_features.id;


--
-- Name: mrt_stations; Type: TABLE; Schema: lateterm; Owner: -
--

CREATE TABLE lateterm.mrt_stations (
    id bigint NOT NULL,
    operator character varying(30) NOT NULL,
    station_key character varying(80) NOT NULL,
    name_zh character varying(80) NOT NULL,
    latitude double precision NOT NULL,
    longitude double precision NOT NULL,
    location lateterm.geography(Point,4326) GENERATED ALWAYS AS ((lateterm.st_setsrid(lateterm.st_makepoint(longitude, latitude), 4326))::lateterm.geography) STORED,
    source character varying(100),
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT mrt_stations_latitude_check CHECK (((latitude >= ('-90'::integer)::double precision) AND (latitude <= (90)::double precision))),
    CONSTRAINT mrt_stations_longitude_check CHECK (((longitude >= ('-180'::integer)::double precision) AND (longitude <= (180)::double precision)))
);


--
-- Name: mrt_stations_id_seq; Type: SEQUENCE; Schema: lateterm; Owner: -
--

ALTER TABLE lateterm.mrt_stations ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME lateterm.mrt_stations_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: processed_data; Type: TABLE; Schema: lateterm; Owner: -
--

CREATE TABLE lateterm.processed_data (
    source text NOT NULL,
    fk_source_listing_id bigint NOT NULL,
    layout_type character varying(20),
    bedrooms smallint,
    living_rooms smallint,
    bathrooms smallint,
    rent integer,
    area_sqm real,
    rent_per_ping real,
    floor_type character varying(30),
    current_floor_start smallint,
    current_floor_end smallint,
    total_floor smallint,
    floor_ratio real,
    is_basement boolean,
    is_rooftop_addition boolean,
    is_whole_building boolean,
    district character varying(20),
    road character varying(100),
    nearest_mrt_distance_m integer,
    nearest_bus_distance_m integer,
    has_mrt boolean,
    mrt_distance_bucket character varying(20),
    shopping_center_count smallint,
    restaurant_count smallint,
    elementary_count smallint,
    middle_school_count smallint,
    college_count smallint,
    nearest_elementary_distance_m integer,
    nearest_middle_school_distance_m integer,
    nearest_college_distance_m integer,
    refrigerator boolean,
    washing_machine boolean,
    tv boolean,
    air_conditioner boolean,
    water_heater boolean,
    bed boolean,
    wardrobe boolean,
    cable boolean,
    internet boolean,
    gas boolean,
    sofa boolean,
    has_table boolean,
    balcony boolean,
    elevator boolean,
    parking boolean,
    facility_score smallint,
    balcony_count smallint,
    pet boolean,
    cook boolean,
    rental_period_months smallint,
    upload_date date,
    kind smallint,
    allow_student boolean,
    allow_worker boolean,
    allow_family boolean
);


--
-- Name: source_listings; Type: TABLE; Schema: lateterm; Owner: -
--

CREATE TABLE lateterm.source_listings (
    id bigint NOT NULL,
    source character varying(50) NOT NULL,
    source_listing_id bigint NOT NULL,
    kind integer,
    source_history_date date,
    first_seen_at timestamp with time zone NOT NULL,
    last_seen_at timestamp with time zone NOT NULL,
    is_active boolean NOT NULL,
    delisted_at timestamp with time zone,
    missing_count integer NOT NULL
);


--
-- Name: source_listings_id_seq; Type: SEQUENCE; Schema: lateterm; Owner: -
--

CREATE SEQUENCE lateterm.source_listings_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: source_listings_id_seq; Type: SEQUENCE OWNED BY; Schema: lateterm; Owner: -
--

ALTER SEQUENCE lateterm.source_listings_id_seq OWNED BY lateterm.source_listings.id;


--
-- Name: geocoding_cache id; Type: DEFAULT; Schema: lateterm; Owner: -
--

ALTER TABLE ONLY lateterm.geocoding_cache ALTER COLUMN id SET DEFAULT nextval('lateterm.geocoding_cache_id_seq'::regclass);


--
-- Name: listing id; Type: DEFAULT; Schema: lateterm; Owner: -
--

ALTER TABLE ONLY lateterm.listing ALTER COLUMN id SET DEFAULT nextval('lateterm.listing_id_seq'::regclass);


--
-- Name: ml_listing_features id; Type: DEFAULT; Schema: lateterm; Owner: -
--

ALTER TABLE ONLY lateterm.ml_listing_features ALTER COLUMN id SET DEFAULT nextval('lateterm.ml_listing_features_id_seq'::regclass);


--
-- Name: source_listings id; Type: DEFAULT; Schema: lateterm; Owner: -
--

ALTER TABLE ONLY lateterm.source_listings ALTER COLUMN id SET DEFAULT nextval('lateterm.source_listings_id_seq'::regclass);


--
-- Name: geocoding_cache geocoding_cache_pkey; Type: CONSTRAINT; Schema: lateterm; Owner: -
--

ALTER TABLE ONLY lateterm.geocoding_cache
    ADD CONSTRAINT geocoding_cache_pkey PRIMARY KEY (id);


--
-- Name: geocoding_cache geocoding_cache_provider_query_address_key; Type: CONSTRAINT; Schema: lateterm; Owner: -
--

ALTER TABLE ONLY lateterm.geocoding_cache
    ADD CONSTRAINT geocoding_cache_provider_query_address_key UNIQUE (provider, query_address);


--
-- Name: listing listing_pkey; Type: CONSTRAINT; Schema: lateterm; Owner: -
--

ALTER TABLE ONLY lateterm.listing
    ADD CONSTRAINT listing_pkey PRIMARY KEY (id);


--
-- Name: ml_listing_features ml_listing_features_pkey; Type: CONSTRAINT; Schema: lateterm; Owner: -
--

ALTER TABLE ONLY lateterm.ml_listing_features
    ADD CONSTRAINT ml_listing_features_pkey PRIMARY KEY (id);


--
-- Name: ml_listing_features ml_listing_features_source_listing_fk_key; Type: CONSTRAINT; Schema: lateterm; Owner: -
--

ALTER TABLE ONLY lateterm.ml_listing_features
    ADD CONSTRAINT ml_listing_features_source_listing_fk_key UNIQUE (source_listing_fk);


--
-- Name: mrt_stations mrt_stations_pkey; Type: CONSTRAINT; Schema: lateterm; Owner: -
--

ALTER TABLE ONLY lateterm.mrt_stations
    ADD CONSTRAINT mrt_stations_pkey PRIMARY KEY (id);


--
-- Name: source_listings source_listings_pkey; Type: CONSTRAINT; Schema: lateterm; Owner: -
--

ALTER TABLE ONLY lateterm.source_listings
    ADD CONSTRAINT source_listings_pkey PRIMARY KEY (id);


--
-- Name: processed_data uq_listing_id_processed_data; Type: CONSTRAINT; Schema: lateterm; Owner: -
--

ALTER TABLE ONLY lateterm.processed_data
    ADD CONSTRAINT uq_listing_id_processed_data UNIQUE (source, fk_source_listing_id);


--
-- Name: mrt_stations uq_mrt_station_key; Type: CONSTRAINT; Schema: lateterm; Owner: -
--

ALTER TABLE ONLY lateterm.mrt_stations
    ADD CONSTRAINT uq_mrt_station_key UNIQUE (operator, station_key);


--
-- Name: source_listings uq_source_listing; Type: CONSTRAINT; Schema: lateterm; Owner: -
--

ALTER TABLE ONLY lateterm.source_listings
    ADD CONSTRAINT uq_source_listing UNIQUE (source, source_listing_id);


--
-- Name: listing uq_source_listing_id; Type: CONSTRAINT; Schema: lateterm; Owner: -
--

ALTER TABLE ONLY lateterm.listing
    ADD CONSTRAINT uq_source_listing_id UNIQUE (source, fk_source_listing_id);


--
-- Name: idx_mrt_stations_location; Type: INDEX; Schema: lateterm; Owner: -
--

CREATE INDEX idx_mrt_stations_location ON lateterm.mrt_stations USING gist (location);


--
-- Name: processed_data fk_listing_processed_data; Type: FK CONSTRAINT; Schema: lateterm; Owner: -
--

ALTER TABLE ONLY lateterm.processed_data
    ADD CONSTRAINT fk_listing_processed_data FOREIGN KEY (source, fk_source_listing_id) REFERENCES lateterm.source_listings(source, source_listing_id);


--
-- Name: listing fk_listing_source_listing; Type: FK CONSTRAINT; Schema: lateterm; Owner: -
--

ALTER TABLE ONLY lateterm.listing
    ADD CONSTRAINT fk_listing_source_listing FOREIGN KEY (source, fk_source_listing_id) REFERENCES lateterm.source_listings(source, source_listing_id);


--
-- Name: ml_listing_features ml_listing_features_source_listing_fk_fkey; Type: FK CONSTRAINT; Schema: lateterm; Owner: -
--

ALTER TABLE ONLY lateterm.ml_listing_features
    ADD CONSTRAINT ml_listing_features_source_listing_fk_fkey FOREIGN KEY (source_listing_fk) REFERENCES lateterm.source_listings(id);
