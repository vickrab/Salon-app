--
-- PostgreSQL database dump
--

\restrict Lscacp8KgbKvp8WPY00syKtO1avn6X9Vl6qNvx5ElL4hVOBnjHMXMLUSFjGp63N

-- Dumped from database version 16.15
-- Dumped by pg_dump version 16.15

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- Name: fn_assign_karyawan(); Type: FUNCTION; Schema: public; Owner: postgres
--

CREATE FUNCTION public.fn_assign_karyawan() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
BEGIN
    UPDATE karyawan
    SET status_tersedia = FALSE,
        last_assigned_at = CURRENT_TIMESTAMP
    WHERE id_karyawan = NEW.id_karyawan;
    RETURN NEW;
END;
$$;


ALTER FUNCTION public.fn_assign_karyawan() OWNER TO postgres;

--
-- Name: fn_selesai_atau_batal_penugasan(); Type: FUNCTION; Schema: public; Owner: postgres
--

CREATE FUNCTION public.fn_selesai_atau_batal_penugasan() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
DECLARE
    v_persen_komisi DECIMAL(5,2);
    v_avg_rating DECIMAL(3,2);
BEGIN
    IF NEW.status_tugas = 'Selesai' AND OLD.status_tugas <> 'Selesai' THEN
        SELECT persentase_komisi INTO v_persen_komisi 
        FROM karyawan WHERE id_karyawan = NEW.id_karyawan;

        NEW.komisi_tercatat := NEW.harga_disepakati * (v_persen_komisi / 100.0);
        NEW.waktu_selesai := CURRENT_TIMESTAMP;

        UPDATE karyawan
        SET akumulasi_nilai = akumulasi_nilai + NEW.harga_disepakati,
            status_tersedia = TRUE
        WHERE id_karyawan = NEW.id_karyawan;

        IF NEW.rating_customer IS NOT NULL THEN
            SELECT COALESCE(AVG(rating_customer), 0) INTO v_avg_rating
            FROM detail_penugasan
            WHERE id_karyawan = NEW.id_karyawan AND rating_customer IS NOT NULL;

            UPDATE karyawan SET rating_rata_rata = v_avg_rating
            WHERE id_karyawan = NEW.id_karyawan;
        END IF;

    ELSIF NEW.status_tugas = 'Dibatalkan' AND OLD.status_tugas <> 'Dibatalkan' THEN
        UPDATE karyawan
        SET status_tersedia = TRUE
        WHERE id_karyawan = NEW.id_karyawan;
    END IF;

    RETURN NEW;
END;
$$;


ALTER FUNCTION public.fn_selesai_atau_batal_penugasan() OWNER TO postgres;

SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: customer_salon_profiles; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.customer_salon_profiles (
    id_profile integer NOT NULL,
    id_customer integer NOT NULL,
    tipe_rambut_kulit character varying(100),
    riwayat_alergi text,
    catatan_stylist text
);


ALTER TABLE public.customer_salon_profiles OWNER TO postgres;

--
-- Name: customer_salon_profiles_id_profile_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.customer_salon_profiles_id_profile_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.customer_salon_profiles_id_profile_seq OWNER TO postgres;

--
-- Name: customer_salon_profiles_id_profile_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.customer_salon_profiles_id_profile_seq OWNED BY public.customer_salon_profiles.id_profile;


--
-- Name: customers; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.customers (
    id_customer integer NOT NULL,
    nama_lengkap character varying(100) NOT NULL,
    no_hp character varying(20) NOT NULL,
    email character varying(100),
    jenis_kelamin character varying(1),
    tanggal_lahir date,
    poin_loyalty integer DEFAULT 0,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT customers_jenis_kelamin_check CHECK (((jenis_kelamin)::text = ANY ((ARRAY['L'::character varying, 'P'::character varying])::text[])))
);


ALTER TABLE public.customers OWNER TO postgres;

--
-- Name: customers_id_customer_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.customers_id_customer_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.customers_id_customer_seq OWNER TO postgres;

--
-- Name: customers_id_customer_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.customers_id_customer_seq OWNED BY public.customers.id_customer;


--
-- Name: detail_penugasan; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.detail_penugasan (
    id_penugasan integer NOT NULL,
    id_transaksi integer NOT NULL,
    id_layanan integer NOT NULL,
    id_karyawan integer NOT NULL,
    harga_disepakati numeric(12,2) NOT NULL,
    komisi_tercatat numeric(12,2) DEFAULT 0.00,
    waktu_mulai timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    waktu_selesai timestamp without time zone,
    status_tugas character varying(20) DEFAULT 'Proses'::character varying,
    rating_customer integer,
    CONSTRAINT detail_penugasan_rating_customer_check CHECK (((rating_customer >= 1) AND (rating_customer <= 5))),
    CONSTRAINT detail_penugasan_status_tugas_check CHECK (((status_tugas)::text = ANY ((ARRAY['Proses'::character varying, 'Selesai'::character varying, 'Dibatalkan'::character varying])::text[])))
);


ALTER TABLE public.detail_penugasan OWNER TO postgres;

--
-- Name: detail_penugasan_id_penugasan_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.detail_penugasan_id_penugasan_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.detail_penugasan_id_penugasan_seq OWNER TO postgres;

--
-- Name: detail_penugasan_id_penugasan_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.detail_penugasan_id_penugasan_seq OWNED BY public.detail_penugasan.id_penugasan;


--
-- Name: karyawan; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.karyawan (
    id_karyawan integer NOT NULL,
    nama character varying(100) NOT NULL,
    kontak character varying(20) NOT NULL,
    role character varying(20) NOT NULL,
    status_tersedia boolean DEFAULT true,
    akumulasi_nilai numeric(12,2) DEFAULT 0.00,
    persentase_komisi numeric(5,2) DEFAULT 30.00,
    rating_rata_rata numeric(3,2) DEFAULT 0.00,
    last_assigned_at timestamp without time zone DEFAULT '1970-01-01 00:00:00'::timestamp without time zone,
    CONSTRAINT karyawan_role_check CHECK (((role)::text = ANY ((ARRAY['Manager'::character varying, 'Stylist'::character varying, 'Therapist'::character varying, 'Kasir'::character varying])::text[])))
);


ALTER TABLE public.karyawan OWNER TO postgres;

--
-- Name: karyawan_id_karyawan_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.karyawan_id_karyawan_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.karyawan_id_karyawan_seq OWNER TO postgres;

--
-- Name: karyawan_id_karyawan_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.karyawan_id_karyawan_seq OWNED BY public.karyawan.id_karyawan;


--
-- Name: karyawan_skills; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.karyawan_skills (
    id_karyawan integer NOT NULL,
    id_skill integer NOT NULL,
    level_keahlian character varying(20) DEFAULT 'Junior'::character varying,
    CONSTRAINT karyawan_skills_level_keahlian_check CHECK (((level_keahlian)::text = ANY ((ARRAY['Junior'::character varying, 'Senior'::character varying, 'Master'::character varying])::text[])))
);


ALTER TABLE public.karyawan_skills OWNER TO postgres;

--
-- Name: layanan_salon; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.layanan_salon (
    id_layanan integer NOT NULL,
    nama_layanan character varying(100) NOT NULL,
    kategori character varying(50) NOT NULL,
    id_skill_dibutuhkan integer NOT NULL,
    harga_dasar numeric(12,2) NOT NULL,
    estimasi_durasi_menit integer NOT NULL
);


ALTER TABLE public.layanan_salon OWNER TO postgres;

--
-- Name: layanan_salon_id_layanan_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.layanan_salon_id_layanan_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.layanan_salon_id_layanan_seq OWNER TO postgres;

--
-- Name: layanan_salon_id_layanan_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.layanan_salon_id_layanan_seq OWNED BY public.layanan_salon.id_layanan;


--
-- Name: reservasi_antrean; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.reservasi_antrean (
    id_reservasi integer NOT NULL,
    id_customer integer NOT NULL,
    waktu_booking timestamp without time zone NOT NULL,
    tipe_kedatangan character varying(20) NOT NULL,
    status_antrean character varying(20) DEFAULT 'Menunggu'::character varying,
    catatan_request text,
    CONSTRAINT reservasi_antrean_status_antrean_check CHECK (((status_antrean)::text = ANY ((ARRAY['Menunggu'::character varying, 'Diproses'::character varying, 'Selesai'::character varying, 'Batal'::character varying])::text[]))),
    CONSTRAINT reservasi_antrean_tipe_kedatangan_check CHECK (((tipe_kedatangan)::text = ANY ((ARRAY['Walk-in'::character varying, 'Booking'::character varying])::text[])))
);


ALTER TABLE public.reservasi_antrean OWNER TO postgres;

--
-- Name: reservasi_antrean_id_reservasi_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.reservasi_antrean_id_reservasi_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.reservasi_antrean_id_reservasi_seq OWNER TO postgres;

--
-- Name: reservasi_antrean_id_reservasi_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.reservasi_antrean_id_reservasi_seq OWNED BY public.reservasi_antrean.id_reservasi;


--
-- Name: skills; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.skills (
    id_skill integer NOT NULL,
    nama_skill character varying(50) NOT NULL,
    deskripsi text
);


ALTER TABLE public.skills OWNER TO postgres;

--
-- Name: skills_id_skill_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.skills_id_skill_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.skills_id_skill_seq OWNER TO postgres;

--
-- Name: skills_id_skill_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.skills_id_skill_seq OWNED BY public.skills.id_skill;


--
-- Name: transaksi_header; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.transaksi_header (
    id_transaksi integer NOT NULL,
    id_customer integer NOT NULL,
    id_reservasi integer,
    id_manager integer NOT NULL,
    total_tagihan numeric(12,2) DEFAULT 0.00,
    metode_pembayaran character varying(20),
    status_pembayaran character varying(20) DEFAULT 'Belum Lunas'::character varying,
    waktu_transaksi timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT transaksi_header_metode_pembayaran_check CHECK (((metode_pembayaran)::text = ANY ((ARRAY['Tunai'::character varying, 'QRIS'::character varying, 'Debit'::character varying, 'Transfer'::character varying])::text[]))),
    CONSTRAINT transaksi_header_status_pembayaran_check CHECK (((status_pembayaran)::text = ANY ((ARRAY['Belum Lunas'::character varying, 'Lunas'::character varying, 'Batal'::character varying])::text[])))
);


ALTER TABLE public.transaksi_header OWNER TO postgres;

--
-- Name: transaksi_header_id_transaksi_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.transaksi_header_id_transaksi_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.transaksi_header_id_transaksi_seq OWNER TO postgres;

--
-- Name: transaksi_header_id_transaksi_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.transaksi_header_id_transaksi_seq OWNED BY public.transaksi_header.id_transaksi;


--
-- Name: customer_salon_profiles id_profile; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.customer_salon_profiles ALTER COLUMN id_profile SET DEFAULT nextval('public.customer_salon_profiles_id_profile_seq'::regclass);


--
-- Name: customers id_customer; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.customers ALTER COLUMN id_customer SET DEFAULT nextval('public.customers_id_customer_seq'::regclass);


--
-- Name: detail_penugasan id_penugasan; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.detail_penugasan ALTER COLUMN id_penugasan SET DEFAULT nextval('public.detail_penugasan_id_penugasan_seq'::regclass);


--
-- Name: karyawan id_karyawan; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.karyawan ALTER COLUMN id_karyawan SET DEFAULT nextval('public.karyawan_id_karyawan_seq'::regclass);


--
-- Name: layanan_salon id_layanan; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.layanan_salon ALTER COLUMN id_layanan SET DEFAULT nextval('public.layanan_salon_id_layanan_seq'::regclass);


--
-- Name: reservasi_antrean id_reservasi; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.reservasi_antrean ALTER COLUMN id_reservasi SET DEFAULT nextval('public.reservasi_antrean_id_reservasi_seq'::regclass);


--
-- Name: skills id_skill; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.skills ALTER COLUMN id_skill SET DEFAULT nextval('public.skills_id_skill_seq'::regclass);


--
-- Name: transaksi_header id_transaksi; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.transaksi_header ALTER COLUMN id_transaksi SET DEFAULT nextval('public.transaksi_header_id_transaksi_seq'::regclass);


--
-- Data for Name: customer_salon_profiles; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.customer_salon_profiles (id_profile, id_customer, tipe_rambut_kulit, riwayat_alergi, catatan_stylist) FROM stdin;
\.


--
-- Data for Name: customers; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.customers (id_customer, nama_lengkap, no_hp, email, jenis_kelamin, tanggal_lahir, poin_loyalty, created_at) FROM stdin;
1	Clara	0819999999	\N	\N	\N	0	2026-11-17 20:58:49.942859
\.


--
-- Data for Name: detail_penugasan; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.detail_penugasan (id_penugasan, id_transaksi, id_layanan, id_karyawan, harga_disepakati, komisi_tercatat, waktu_mulai, waktu_selesai, status_tugas, rating_customer) FROM stdin;
1	1	1	3	350000.00	122500.00	2026-11-17 21:19:00.083491	2026-11-17 21:19:00.083491	Selesai	5
\.


--
-- Data for Name: karyawan; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.karyawan (id_karyawan, nama, kontak, role, status_tersedia, akumulasi_nilai, persentase_komisi, rating_rata_rata, last_assigned_at) FROM stdin;
1	Budi (Manager)	0811111111	Manager	t	0.00	0.00	0.00	1970-01-01 00:00:00
2	Siska	0812222222	Stylist	t	450000.00	35.00	0.00	1970-01-01 00:00:00
3	Rina	0813333333	Stylist	t	650000.00	35.00	0.00	2026-11-17 21:19:00.083491
\.


--
-- Data for Name: karyawan_skills; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.karyawan_skills (id_karyawan, id_skill, level_keahlian) FROM stdin;
2	2	Senior
3	2	Senior
\.


--
-- Data for Name: layanan_salon; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.layanan_salon (id_layanan, nama_layanan, kategori, id_skill_dibutuhkan, harga_dasar, estimasi_durasi_menit) FROM stdin;
1	Full Hair Coloring	Hair	2	350000.00	120
\.


--
-- Data for Name: reservasi_antrean; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.reservasi_antrean (id_reservasi, id_customer, waktu_booking, tipe_kedatangan, status_antrean, catatan_request) FROM stdin;
\.


--
-- Data for Name: skills; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.skills (id_skill, nama_skill, deskripsi) FROM stdin;
1	Hair Cutting	\N
2	Hair Coloring	\N
3	Creambath & Spa	\N
\.


--
-- Data for Name: transaksi_header; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.transaksi_header (id_transaksi, id_customer, id_reservasi, id_manager, total_tagihan, metode_pembayaran, status_pembayaran, waktu_transaksi) FROM stdin;
1	1	\N	1	350000.00	QRIS	Lunas	2026-11-17 21:19:00.083491
\.


--
-- Name: customer_salon_profiles_id_profile_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.customer_salon_profiles_id_profile_seq', 1, false);


--
-- Name: customers_id_customer_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.customers_id_customer_seq', 1, true);


--
-- Name: detail_penugasan_id_penugasan_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.detail_penugasan_id_penugasan_seq', 1, true);


--
-- Name: karyawan_id_karyawan_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.karyawan_id_karyawan_seq', 3, true);


--
-- Name: layanan_salon_id_layanan_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.layanan_salon_id_layanan_seq', 1, true);


--
-- Name: reservasi_antrean_id_reservasi_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.reservasi_antrean_id_reservasi_seq', 1, false);


--
-- Name: skills_id_skill_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.skills_id_skill_seq', 3, true);


--
-- Name: transaksi_header_id_transaksi_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.transaksi_header_id_transaksi_seq', 1, true);


--
-- Name: customer_salon_profiles customer_salon_profiles_id_customer_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.customer_salon_profiles
    ADD CONSTRAINT customer_salon_profiles_id_customer_key UNIQUE (id_customer);


--
-- Name: customer_salon_profiles customer_salon_profiles_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.customer_salon_profiles
    ADD CONSTRAINT customer_salon_profiles_pkey PRIMARY KEY (id_profile);


--
-- Name: customers customers_no_hp_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.customers
    ADD CONSTRAINT customers_no_hp_key UNIQUE (no_hp);


--
-- Name: customers customers_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.customers
    ADD CONSTRAINT customers_pkey PRIMARY KEY (id_customer);


--
-- Name: detail_penugasan detail_penugasan_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.detail_penugasan
    ADD CONSTRAINT detail_penugasan_pkey PRIMARY KEY (id_penugasan);


--
-- Name: karyawan karyawan_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.karyawan
    ADD CONSTRAINT karyawan_pkey PRIMARY KEY (id_karyawan);


--
-- Name: karyawan_skills karyawan_skills_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.karyawan_skills
    ADD CONSTRAINT karyawan_skills_pkey PRIMARY KEY (id_karyawan, id_skill);


--
-- Name: layanan_salon layanan_salon_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.layanan_salon
    ADD CONSTRAINT layanan_salon_pkey PRIMARY KEY (id_layanan);


--
-- Name: reservasi_antrean reservasi_antrean_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.reservasi_antrean
    ADD CONSTRAINT reservasi_antrean_pkey PRIMARY KEY (id_reservasi);


--
-- Name: skills skills_nama_skill_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.skills
    ADD CONSTRAINT skills_nama_skill_key UNIQUE (nama_skill);


--
-- Name: skills skills_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.skills
    ADD CONSTRAINT skills_pkey PRIMARY KEY (id_skill);


--
-- Name: transaksi_header transaksi_header_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.transaksi_header
    ADD CONSTRAINT transaksi_header_pkey PRIMARY KEY (id_transaksi);


--
-- Name: detail_penugasan trg_after_insert_penugasan; Type: TRIGGER; Schema: public; Owner: postgres
--

CREATE TRIGGER trg_after_insert_penugasan AFTER INSERT ON public.detail_penugasan FOR EACH ROW EXECUTE FUNCTION public.fn_assign_karyawan();


--
-- Name: detail_penugasan trg_before_update_penugasan; Type: TRIGGER; Schema: public; Owner: postgres
--

CREATE TRIGGER trg_before_update_penugasan BEFORE UPDATE ON public.detail_penugasan FOR EACH ROW EXECUTE FUNCTION public.fn_selesai_atau_batal_penugasan();


--
-- Name: customer_salon_profiles customer_salon_profiles_id_customer_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.customer_salon_profiles
    ADD CONSTRAINT customer_salon_profiles_id_customer_fkey FOREIGN KEY (id_customer) REFERENCES public.customers(id_customer) ON DELETE CASCADE;


--
-- Name: detail_penugasan detail_penugasan_id_karyawan_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.detail_penugasan
    ADD CONSTRAINT detail_penugasan_id_karyawan_fkey FOREIGN KEY (id_karyawan) REFERENCES public.karyawan(id_karyawan);


--
-- Name: detail_penugasan detail_penugasan_id_layanan_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.detail_penugasan
    ADD CONSTRAINT detail_penugasan_id_layanan_fkey FOREIGN KEY (id_layanan) REFERENCES public.layanan_salon(id_layanan);


--
-- Name: detail_penugasan detail_penugasan_id_transaksi_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.detail_penugasan
    ADD CONSTRAINT detail_penugasan_id_transaksi_fkey FOREIGN KEY (id_transaksi) REFERENCES public.transaksi_header(id_transaksi) ON DELETE CASCADE;


--
-- Name: karyawan_skills karyawan_skills_id_karyawan_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.karyawan_skills
    ADD CONSTRAINT karyawan_skills_id_karyawan_fkey FOREIGN KEY (id_karyawan) REFERENCES public.karyawan(id_karyawan) ON DELETE CASCADE;


--
-- Name: karyawan_skills karyawan_skills_id_skill_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.karyawan_skills
    ADD CONSTRAINT karyawan_skills_id_skill_fkey FOREIGN KEY (id_skill) REFERENCES public.skills(id_skill) ON DELETE CASCADE;


--
-- Name: layanan_salon layanan_salon_id_skill_dibutuhkan_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.layanan_salon
    ADD CONSTRAINT layanan_salon_id_skill_dibutuhkan_fkey FOREIGN KEY (id_skill_dibutuhkan) REFERENCES public.skills(id_skill);


--
-- Name: reservasi_antrean reservasi_antrean_id_customer_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.reservasi_antrean
    ADD CONSTRAINT reservasi_antrean_id_customer_fkey FOREIGN KEY (id_customer) REFERENCES public.customers(id_customer);


--
-- Name: transaksi_header transaksi_header_id_customer_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.transaksi_header
    ADD CONSTRAINT transaksi_header_id_customer_fkey FOREIGN KEY (id_customer) REFERENCES public.customers(id_customer);


--
-- Name: transaksi_header transaksi_header_id_manager_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.transaksi_header
    ADD CONSTRAINT transaksi_header_id_manager_fkey FOREIGN KEY (id_manager) REFERENCES public.karyawan(id_karyawan);


--
-- Name: transaksi_header transaksi_header_id_reservasi_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.transaksi_header
    ADD CONSTRAINT transaksi_header_id_reservasi_fkey FOREIGN KEY (id_reservasi) REFERENCES public.reservasi_antrean(id_reservasi);


--
-- PostgreSQL database dump complete
--

\unrestrict Lscacp8KgbKvp8WPY00syKtO1avn6X9Vl6qNvx5ElL4hVOBnjHMXMLUSFjGp63N

