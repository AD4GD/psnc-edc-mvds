package pl.psnc.edc.dataspace;

import java.util.Optional;

class InMemoryDataspaceDescriptionStore implements DataspaceDescriptionStore {

    private volatile String description;
    private volatile String issuerList;

    @Override
    public Optional<String> load() {
        return Optional.ofNullable(description);
    }

    @Override
    public void save(String description) {
        this.description = description;
    }

    @Override
    public void delete() {
        description = null;
    }

    @Override
    public Optional<String> loadIssuerList() {
        return Optional.ofNullable(issuerList);
    }

    @Override
    public void saveIssuerList(String issuerList) {
        this.issuerList = issuerList;
    }
}
