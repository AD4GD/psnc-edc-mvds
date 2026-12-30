package pl.psnc.edc.dataspace;

import org.eclipse.edc.runtime.metamodel.annotation.Provider;
import org.eclipse.edc.spi.system.ServiceExtension;

/** Keeps the description in memory when the runtime has no database; in its own extension, or injecting it would be a cycle. */
public class DefaultDataspaceDescriptionStoreExtension implements ServiceExtension {

    @Provider(isDefault = true)
    public DataspaceDescriptionStore dataspaceDescriptionStore() {
        return new InMemoryDataspaceDescriptionStore();
    }

    @Provider(isDefault = true)
    public VerifiedCredentialStore verifiedCredentialStore() {
        return new InMemoryVerifiedCredentialStore();
    }
}
