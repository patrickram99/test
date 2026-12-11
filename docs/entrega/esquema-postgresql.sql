--
-- PostgreSQL database dump
--

\restrict Th3o8swVCWvLDtRySbhiwYjoWCkJ3vwrlGQCaRBdWuzX77oEMxgfnFaEe2SINYn

-- Dumped from database version 16.16
-- Dumped by pg_dump version 16.16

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

SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: alembic_version; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.alembic_version (
    version_num character varying(32) NOT NULL
);


--
-- Name: certificate_authority; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.certificate_authority (
    id integer NOT NULL,
    subject character varying(500) NOT NULL,
    serial character varying(64) NOT NULL,
    not_before timestamp with time zone NOT NULL,
    not_after timestamp with time zone NOT NULL,
    pem text NOT NULL,
    created_at timestamp with time zone NOT NULL
);


--
-- Name: certificates; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.certificates (
    id integer NOT NULL,
    serial character varying(64) NOT NULL,
    subject character varying(500) NOT NULL,
    issuer character varying(500) NOT NULL,
    common_name character varying(255) NOT NULL,
    cert_type character varying(16) NOT NULL,
    san json NOT NULL,
    key_algorithm character varying(32) NOT NULL,
    fingerprint_sha256 character varying(64) NOT NULL,
    not_before timestamp with time zone NOT NULL,
    not_after timestamp with time zone NOT NULL,
    pem text NOT NULL,
    key_id character varying(64),
    revoked_at timestamp with time zone,
    revocation_reason character varying(32),
    csr_id integer,
    created_at timestamp with time zone NOT NULL
);


--
-- Name: certificates_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.certificates_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: certificates_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.certificates_id_seq OWNED BY public.certificates.id;


--
-- Name: csr_requests; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.csr_requests (
    id integer NOT NULL,
    pem text NOT NULL,
    subject character varying(500) NOT NULL,
    common_name character varying(255) NOT NULL,
    san json NOT NULL,
    key_algorithm character varying(32) NOT NULL,
    cert_type character varying(16) NOT NULL,
    status character varying(16) NOT NULL,
    key_id character varying(64),
    reject_reason character varying(500),
    created_at timestamp with time zone NOT NULL,
    decided_at timestamp with time zone
);


--
-- Name: csr_requests_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.csr_requests_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: csr_requests_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.csr_requests_id_seq OWNED BY public.csr_requests.id;


--
-- Name: document_signatures; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.document_signatures (
    id integer NOT NULL,
    filename character varying(255) NOT NULL,
    sha256 character varying(64) NOT NULL,
    algorithm character varying(32) NOT NULL,
    signature_b64 text NOT NULL,
    certificate_id integer NOT NULL,
    signed_at timestamp with time zone NOT NULL
);


--
-- Name: document_signatures_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.document_signatures_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: document_signatures_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.document_signatures_id_seq OWNED BY public.document_signatures.id;


--
-- Name: revocation_lists; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.revocation_lists (
    id integer NOT NULL,
    crl_number integer NOT NULL,
    pem text NOT NULL,
    this_update timestamp with time zone NOT NULL,
    next_update timestamp with time zone NOT NULL,
    revoked_count integer NOT NULL
);


--
-- Name: revocation_lists_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.revocation_lists_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: revocation_lists_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.revocation_lists_id_seq OWNED BY public.revocation_lists.id;


--
-- Name: certificates id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.certificates ALTER COLUMN id SET DEFAULT nextval('public.certificates_id_seq'::regclass);


--
-- Name: csr_requests id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.csr_requests ALTER COLUMN id SET DEFAULT nextval('public.csr_requests_id_seq'::regclass);


--
-- Name: document_signatures id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_signatures ALTER COLUMN id SET DEFAULT nextval('public.document_signatures_id_seq'::regclass);


--
-- Name: revocation_lists id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.revocation_lists ALTER COLUMN id SET DEFAULT nextval('public.revocation_lists_id_seq'::regclass);


--
-- Name: alembic_version alembic_version_pkc; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.alembic_version
    ADD CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num);


--
-- Name: certificate_authority certificate_authority_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.certificate_authority
    ADD CONSTRAINT certificate_authority_pkey PRIMARY KEY (id);


--
-- Name: certificates certificates_csr_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.certificates
    ADD CONSTRAINT certificates_csr_id_key UNIQUE (csr_id);


--
-- Name: certificates certificates_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.certificates
    ADD CONSTRAINT certificates_pkey PRIMARY KEY (id);


--
-- Name: csr_requests csr_requests_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.csr_requests
    ADD CONSTRAINT csr_requests_pkey PRIMARY KEY (id);


--
-- Name: document_signatures document_signatures_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_signatures
    ADD CONSTRAINT document_signatures_pkey PRIMARY KEY (id);


--
-- Name: revocation_lists revocation_lists_crl_number_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.revocation_lists
    ADD CONSTRAINT revocation_lists_crl_number_key UNIQUE (crl_number);


--
-- Name: revocation_lists revocation_lists_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.revocation_lists
    ADD CONSTRAINT revocation_lists_pkey PRIMARY KEY (id);


--
-- Name: ix_certificates_not_after; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_certificates_not_after ON public.certificates USING btree (not_after);


--
-- Name: ix_certificates_serial; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX ix_certificates_serial ON public.certificates USING btree (serial);


--
-- Name: ix_csr_requests_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_csr_requests_status ON public.csr_requests USING btree (status);


--
-- Name: certificates certificates_csr_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.certificates
    ADD CONSTRAINT certificates_csr_id_fkey FOREIGN KEY (csr_id) REFERENCES public.csr_requests(id);


--
-- Name: document_signatures document_signatures_certificate_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_signatures
    ADD CONSTRAINT document_signatures_certificate_id_fkey FOREIGN KEY (certificate_id) REFERENCES public.certificates(id);


--
-- PostgreSQL database dump complete
--

\unrestrict Th3o8swVCWvLDtRySbhiwYjoWCkJ3vwrlGQCaRBdWuzX77oEMxgfnFaEe2SINYn
