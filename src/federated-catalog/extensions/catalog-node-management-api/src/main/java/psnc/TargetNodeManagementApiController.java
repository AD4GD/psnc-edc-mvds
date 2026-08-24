package psnc;

import jakarta.ws.rs.Consumes;
import jakarta.ws.rs.DELETE;
import jakarta.ws.rs.GET;
import jakarta.ws.rs.POST;
import jakarta.ws.rs.Path;
import jakarta.ws.rs.PathParam;
import jakarta.ws.rs.Produces;
import jakarta.ws.rs.WebApplicationException;
import jakarta.ws.rs.core.MediaType;
import jakarta.ws.rs.core.Response;
import org.eclipse.edc.crawler.spi.TargetNode;
import org.eclipse.edc.crawler.spi.TargetNodeDirectory;

import java.util.List;
import java.util.Map;

/**
 * Manages the connectors the crawler visits. See README.md for why removal takes the DID in a body.
 */
@Consumes(MediaType.APPLICATION_JSON)
@Produces(MediaType.APPLICATION_JSON)
@Path("/v1/targets")
public class TargetNodeManagementApiController {

    private final TargetNodeDirectory directory;

    public TargetNodeManagementApiController(TargetNodeDirectory directory) {
        this.directory = directory;
    }

    @GET
    public List<TargetNode> getAll() {
        return directory.getAll();
    }

    @POST
    public Response create(TargetNodeDto dto) {
        var id = dto == null ? null : dto.nodeId();
        if (isBlank(id) || isBlank(dto.url)) {
            throw new WebApplicationException("Fields 'participantId' (or 'id') and 'url' are required", 400);
        }

        var node = new TargetNode(
                isBlank(dto.name) ? id : dto.name,
                id,
                dto.url,
                dto.supportedProtocols != null ? dto.supportedProtocols : List.of());

        directory.insert(node); // the SQL directory upserts on id
        return Response.status(Response.Status.CREATED).entity(node).build();
    }

    /** Removal route for every client: the DID travels in the body, so nothing percent-encodes it. */
    @POST
    @Path("delete")
    public Response deleteByBody(TargetNodeDto dto) {
        var id = dto == null ? null : dto.nodeId();
        if (isBlank(id)) {
            throw new WebApplicationException("Field 'participantId' (or 'id') is required", 400);
        }
        return remove(id);
    }

    @DELETE
    @Path("{id}")
    public Response delete(@PathParam("id") String id) {
        if (isBlank(id)) {
            throw new WebApplicationException("id is required", 400);
        }
        return remove(id);
    }

    private Response remove(String id) {
        var match = directory.getAll().stream()
                .map(TargetNode::id)
                .filter(stored -> sameNode(stored, id))
                .findFirst();

        if (match.isEmpty()) {
            return Response.status(Response.Status.NOT_FOUND)
                    .entity(Map.of("message", "No target node with id '%s'".formatted(id)))
                    .build();
        }

        directory.remove(match.get());
        return Response.noContent().build();
    }

    /**
     * A did:web with a port writes the colon as %3A, and the servlet container percent-decodes path
     * params before we see them, so an id off the wire can be a lossy form of the stored one.
     */
    private static boolean sameNode(String storedId, String candidate) {
        return storedId.equals(candidate) || foldEncodedColons(storedId).equals(foldEncodedColons(candidate));
    }

    private static String foldEncodedColons(String id) {
        return id.replace("%3A", ":").replace("%3a", ":");
    }

    private static boolean isBlank(String s) {
        return s == null || s.trim().isEmpty();
    }
}
