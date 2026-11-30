package pl.psnc.edc.extension.edrapi;

import org.eclipse.edc.api.auth.spi.AuthorizationService;
import org.eclipse.edc.edr.spi.store.EndpointDataReferenceStore;
import org.eclipse.edc.edr.spi.types.EndpointDataReferenceEntry;
import org.eclipse.edc.jsonld.spi.JsonLd;
import org.eclipse.edc.runtime.metamodel.annotation.Extension;
import org.eclipse.edc.runtime.metamodel.annotation.Inject;
import org.eclipse.edc.spi.system.ServiceExtension;
import org.eclipse.edc.spi.system.ServiceExtensionContext;
import org.eclipse.edc.spi.types.TypeManager;
import org.eclipse.edc.transform.spi.TypeTransformerRegistry;
import org.eclipse.edc.validator.spi.JsonObjectValidatorRegistry;
import org.eclipse.edc.web.jersey.providers.jsonld.JerseyJsonLdInterceptor;
import org.eclipse.edc.web.spi.WebService;
import org.eclipse.edc.web.spi.configuration.ApiContext;

import static org.eclipse.edc.spi.constants.CoreConstants.JSON_LD;

@Extension(EdrApiV5Extension.NAME)
public class EdrApiV5Extension implements ServiceExtension {

    public static final String NAME = "Management API: EDR cache V5";

    @Inject
    private WebService webService;
    @Inject
    private EndpointDataReferenceStore edrStore;
    @Inject
    private TypeTransformerRegistry transformerRegistry;
    @Inject
    private JsonObjectValidatorRegistry validator;
    @Inject
    private AuthorizationService authorizationService;
    @Inject
    private JsonLd jsonLd;
    @Inject
    private TypeManager typeManager;

    @Override
    public String name() {
        return NAME;
    }

    @Override
    public void initialize(ServiceExtensionContext context) {
        var controller = new EdrApiV5Controller(edrStore, transformerRegistry.forContext("management-api"), validator, authorizationService);
        authorizationService.addLookupFunction(EndpointDataReferenceEntry.class, controller::ownedEntry);
        webService.registerResource(ApiContext.MANAGEMENT, controller);
        webService.registerDynamicResource(ApiContext.MANAGEMENT, EdrApiV5Controller.class,
                new JerseyJsonLdInterceptor(jsonLd, typeManager, JSON_LD, "MANAGEMENT_API:v4"));
    }
}
