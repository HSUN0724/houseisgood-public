-- app 的 5 張表（影像偵測、房間分類、推論與交通快取）。
--
-- 由 PROD 產生，勿手改；schema 有變動時重新產生：
--   pg_dump -d wow --schema-only --schema=app --no-owner --no-privileges
--
-- 產出後移除檔頭的 SET／SELECT set_config 區塊、CREATE SCHEMA 與
-- \restrict／\unrestrict（psql meta-command，psycopg 不認）。
-- 本檔由 migration 以單次 exec_driver_sql 執行。

--
-- Name: bus_stops; Type: TABLE; Schema: app; Owner: -
--

CREATE TABLE app.bus_stops (
    stop_uid character varying(64) NOT NULL,
    stop_id character varying(64),
    city character varying(32),
    name text,
    name_en text,
    address text,
    latitude double precision,
    longitude double precision,
    bearing character varying(8),
    station_id character varying(64),
    source_updated_at timestamp with time zone,
    synced_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: image_detections; Type: TABLE; Schema: app; Owner: -
--

CREATE TABLE app.image_detections (
    listing_id bigint NOT NULL,
    "position" smallint NOT NULL,
    label character varying(40) NOT NULL,
    confidence double precision NOT NULL
);


--
-- Name: image_rooms; Type: TABLE; Schema: app; Owner: -
--

CREATE TABLE app.image_rooms (
    listing_id bigint NOT NULL,
    "position" smallint NOT NULL,
    room character varying(40) NOT NULL,
    confidence double precision NOT NULL
);


--
-- Name: listing_inference; Type: TABLE; Schema: app; Owner: -
--

CREATE TABLE app.listing_inference (
    listing_id bigint NOT NULL,
    inferred_at timestamp with time zone DEFAULT now() NOT NULL,
    image_count integer NOT NULL,
    model character varying(80) NOT NULL
);


--
-- Name: listing_inference_listing_id_seq; Type: SEQUENCE; Schema: app; Owner: -
--

CREATE SEQUENCE app.listing_inference_listing_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: listing_inference_listing_id_seq; Type: SEQUENCE OWNED BY; Schema: app; Owner: -
--

ALTER SEQUENCE app.listing_inference_listing_id_seq OWNED BY app.listing_inference.listing_id;


--
-- Name: listing_transit; Type: TABLE; Schema: app; Owner: -
--

CREATE TABLE app.listing_transit (
    listing_id bigint NOT NULL,
    mrt_station_key character varying,
    mrt_station_name text,
    mrt_distance_m integer,
    bus_stop_uid character varying,
    bus_stop_name text,
    bus_distance_m integer,
    computed_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: listing_transit_listing_id_seq; Type: SEQUENCE; Schema: app; Owner: -
--

CREATE SEQUENCE app.listing_transit_listing_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: listing_transit_listing_id_seq; Type: SEQUENCE OWNED BY; Schema: app; Owner: -
--

ALTER SEQUENCE app.listing_transit_listing_id_seq OWNED BY app.listing_transit.listing_id;


--
-- Name: listing_inference listing_id; Type: DEFAULT; Schema: app; Owner: -
--

ALTER TABLE ONLY app.listing_inference ALTER COLUMN listing_id SET DEFAULT nextval('app.listing_inference_listing_id_seq'::regclass);


--
-- Name: listing_transit listing_id; Type: DEFAULT; Schema: app; Owner: -
--

ALTER TABLE ONLY app.listing_transit ALTER COLUMN listing_id SET DEFAULT nextval('app.listing_transit_listing_id_seq'::regclass);


--
-- Name: bus_stops bus_stops_pkey; Type: CONSTRAINT; Schema: app; Owner: -
--

ALTER TABLE ONLY app.bus_stops
    ADD CONSTRAINT bus_stops_pkey PRIMARY KEY (stop_uid);


--
-- Name: image_detections image_detections_pkey; Type: CONSTRAINT; Schema: app; Owner: -
--

ALTER TABLE ONLY app.image_detections
    ADD CONSTRAINT image_detections_pkey PRIMARY KEY (listing_id, "position", label);


--
-- Name: image_rooms image_rooms_pkey; Type: CONSTRAINT; Schema: app; Owner: -
--

ALTER TABLE ONLY app.image_rooms
    ADD CONSTRAINT image_rooms_pkey PRIMARY KEY (listing_id, "position");


--
-- Name: listing_inference listing_inference_pkey; Type: CONSTRAINT; Schema: app; Owner: -
--

ALTER TABLE ONLY app.listing_inference
    ADD CONSTRAINT listing_inference_pkey PRIMARY KEY (listing_id);


--
-- Name: listing_transit listing_transit_pkey; Type: CONSTRAINT; Schema: app; Owner: -
--

ALTER TABLE ONLY app.listing_transit
    ADD CONSTRAINT listing_transit_pkey PRIMARY KEY (listing_id);
