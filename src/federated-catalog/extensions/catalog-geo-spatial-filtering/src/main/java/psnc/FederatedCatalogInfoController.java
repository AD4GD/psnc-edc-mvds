package psnc;

import jakarta.ws.rs.GET;
import jakarta.ws.rs.Path;
import jakarta.ws.rs.Produces;
import jakarta.ws.rs.core.MediaType;

import java.util.LinkedHashMap;
import java.util.Map;

/**
 * What a connector needs to query this catalog, published next to DSP's {@code /.well-known/dspace-version}: its DID
 * (the DCP token audience), its DSP endpoint and its catalog API. Public, as the DID and the addresses are.
 */
@Path("/.well-known/federated-catalog")
@Produces(MediaType.APPLICATION_JSON)
public class FederatedCatalogInfoController {

    static final String DSP_VERSION = "2025-1";

    private final Map<String, String> info;

    public FederatedCatalogInfoController(String participantId, String dspCallbackAddress) {
        this.info = describe(participantId, dspCallbackAddress);
    }

    @GET
    public Map<String, String> info() {
        return info;
    }

    static Map<String, String> describe(String participantId, String dspCallbackAddress) {
        var dspBase = dspCallbackAddress.replaceAll("/+$", "");
        var info = new LinkedHashMap<String, String>();
        info.put("participantId", participantId);
        info.put("dsp", dspBase + "/" + DSP_VERSION);
        // our deployments route the catalog API next to DSP; a catalog published otherwise leaves it out
        if (dspBase.endsWith("/api/dsp")) {
            info.put("catalogApi", dspBase.substring(0, dspBase.length() - "/dsp".length()) + "/catalog/v4/catalogs/request");
        }
        return info;
    }
}
