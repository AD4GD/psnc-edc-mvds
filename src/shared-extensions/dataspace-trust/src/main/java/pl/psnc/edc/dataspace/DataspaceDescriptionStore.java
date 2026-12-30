package pl.psnc.edc.dataspace;

import java.util.Optional;

/** Keeps the one data space description of this runtime, and its last copy of the signed trusted issuer list. */
public interface DataspaceDescriptionStore {

    Optional<String> load();

    void save(String description);

    void delete();

    Optional<String> loadIssuerList();

    void saveIssuerList(String issuerList);
}
