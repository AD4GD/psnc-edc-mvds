package pl.psnc.edc.dataspace;

import org.eclipse.edc.iam.verifiablecredentials.spi.model.VerifiableCredential;

import java.time.Instant;

/** A credential a counterparty presented; {@code checkedAt} is when its status was last known to be good. */
public record VerifiedCredential(String id, VerifiableCredential credential, Instant checkedAt) {
}
