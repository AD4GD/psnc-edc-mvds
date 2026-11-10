package pl.psnc.edc.extension.dcatdistributions;

import org.eclipse.edc.connector.controlplane.catalog.DefaultDistributionResolver;
import org.eclipse.edc.connector.controlplane.catalog.spi.DataServiceRegistry;
import org.eclipse.edc.connector.controlplane.catalog.spi.DistributionResolver;
import org.eclipse.edc.connector.controlplane.transfer.spi.flow.DataFlowController;
import org.eclipse.edc.runtime.metamodel.annotation.Extension;
import org.eclipse.edc.runtime.metamodel.annotation.Inject;
import org.eclipse.edc.runtime.metamodel.annotation.Provider;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.spi.system.ServiceExtension;
import org.eclipse.edc.spi.types.TypeManager;

import static org.eclipse.edc.spi.constants.CoreConstants.JSON_LD;

@Extension(DcatDistributionsExtension.NAME)
public class DcatDistributionsExtension implements ServiceExtension {

    public static final String NAME = "DCAT Distributions";

    @Inject
    private DataServiceRegistry dataServiceRegistry;
    @Inject
    private DataFlowController dataFlowController;
    @Inject
    private TypeManager typeManager;
    @Inject
    private Monitor monitor;

    @Override
    public String name() {
        return NAME;
    }

    // replaces the default resolver of CatalogDefaultServicesExtension
    @Provider
    public DistributionResolver distributionResolver() {
        return new SourceDistributionResolver(new DefaultDistributionResolver(dataServiceRegistry, dataFlowController),
                typeManager.getMapper(JSON_LD), monitor.withPrefix(NAME));
    }
}
