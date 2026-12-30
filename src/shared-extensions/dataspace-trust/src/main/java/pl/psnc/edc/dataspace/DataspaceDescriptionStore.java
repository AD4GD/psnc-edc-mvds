package pl.psnc.edc.dataspace;

import java.util.Optional;

/** Keeps the one data space description of this runtime. */
public interface DataspaceDescriptionStore {

    Optional<String> load();

    void save(String description);

    void delete();
}
