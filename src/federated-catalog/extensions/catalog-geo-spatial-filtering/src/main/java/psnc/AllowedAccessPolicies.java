package psnc;

import org.eclipse.edc.spi.query.Criterion;

/**
 * The access policies a requester satisfies, as a JSON array of the policies the cache stores. Without it a query
 * sees public offers only. A query body cannot carry one: its operands are strings.
 */
public record AllowedAccessPolicies(String policiesJson) {

    public static final String OPERATOR = "access:policies";

    public Criterion criterion() {
        return new Criterion("*", OPERATOR, this);
    }
}
