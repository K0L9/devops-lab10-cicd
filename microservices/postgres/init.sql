-- Uruchamiane raz, przy pierwszym starcie kontenera postgres (pusty wolumen).
-- Baza "orders" powstaje z POSTGRES_DB; tu dodajemy osobną bazę dla serwisu płatności
-- (wzorzec "database per service" – każdy mikroserwis ma własne dane).
CREATE DATABASE payments;
