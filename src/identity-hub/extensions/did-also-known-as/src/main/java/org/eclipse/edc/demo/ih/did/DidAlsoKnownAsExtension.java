package org.eclipse.edc.demo.ih.did;

import org.eclipse.edc.runtime.metamodel.annotation.Extension;
import org.eclipse.edc.runtime.metamodel.annotation.Inject;
import org.eclipse.edc.spi.system.ServiceExtension;
import org.eclipse.edc.spi.system.ServiceExtensionContext;
import org.eclipse.edc.web.spi.WebService;

/** Adds the participant's iSHARE identifier to {@code alsoKnownAs} in the DID document, which IH 0.17 does not write. */
@Extension(DidAlsoKnownAsExtension.NAME)
public class DidAlsoKnownAsExtension implements ServiceExtension {

    public static final String NAME = "DID document alsoKnownAs";
    // the web context of IH's did:web document (LocalDidPublisherExtension)
    static final String DID_CONTEXT = "did";
    // not an injected @Setting: EDC treats an empty default as 'required'
    static final String SETTING = "psnc.ih.did.alsoknownas";

    @Inject
    private WebService webService;

    @Override
    public String name() {
        return NAME;
    }

    @Override
    public void initialize(ServiceExtensionContext context) {
        var configured = context.getSetting(SETTING, "");
        webService.registerResource(DID_CONTEXT, new DidAlsoKnownAsInterceptor(DidAlsoKnownAsInterceptor.parse(configured)));
    }
}
