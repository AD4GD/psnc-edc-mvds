package com.psnc.connector.policy.vc;

import org.eclipse.edc.iam.verifiablecredentials.spi.model.VerifiableCredential;

import java.util.ArrayList;
import java.util.Collection;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Set;

/**
 * Reads the iSHARE claims the {@code role} and {@code legalAdherence} concepts evaluate. The credential's JSON-LD
 * context publishes them as {@code dataspaces[].roles[].type}, {@code frameworks[].roles[].type} and
 * {@code ...roles[].legalAdherence}; this helper accepts both compact and expanded keys because the parser does
 * not expand nested claim maps.
 */
public final class IShareClaims {

    private static final String DATASPACES = "dataspaces";
    private static final String FRAMEWORKS = "frameworks";
    private static final String ROLES = "roles";
    private static final String TYPE = "type";
    private static final String LEGAL_ADHERENCE = "legalAdherence";
    private static final String ID = "id";

    private IShareClaims() {
    }

    public static List<String> roles(VerifiableCredential credential) {
        var roles = new ArrayList<String>();
        for (var subject : credential.getCredentialSubject()) {
            for (var dataspace : maps(claim(subject.getClaims(), DATASPACES))) {
                roles.addAll(types(claim(dataspace, ROLES)));
            }
            for (var framework : maps(claim(subject.getClaims(), FRAMEWORKS))) {
                roles.addAll(types(claim(framework, ROLES)));
            }
        }
        return roles;
    }

    /** Ids of the {@code dataspaces[]} entries: the dataspace definition URLs the credential's subject belongs to. */
    public static Set<String> dataspaceIds(VerifiableCredential credential) {
        var ids = new LinkedHashSet<String>();
        for (var subject : credential.getCredentialSubject()) {
            maps(claim(subject.getClaims(), DATASPACES)).forEach(dataspace -> ids.addAll(idOf(dataspace)));
        }
        return ids;
    }

    /** Role types of the {@code dataspaces[]} entries with the given id only; roles of other dataspaces do not count. */
    public static List<String> rolesInDataspace(VerifiableCredential credential, String dataspaceId) {
        var roles = new ArrayList<String>();
        for (var subject : credential.getCredentialSubject()) {
            for (var dataspace : maps(claim(subject.getClaims(), DATASPACES))) {
                if (idOf(dataspace).contains(dataspaceId)) {
                    roles.addAll(types(claim(dataspace, ROLES)));
                }
            }
        }
        return roles;
    }

    public static Set<Boolean> legalAdherence(VerifiableCredential credential) {
        var values = new LinkedHashSet<Boolean>();
        for (var subject : credential.getCredentialSubject()) {
            for (var dataspace : maps(claim(subject.getClaims(), DATASPACES))) {
                addBoolean(values, claim(dataspace, LEGAL_ADHERENCE));
                rolesOf(dataspace).forEach(role -> addBoolean(values, claim(role, LEGAL_ADHERENCE)));
            }
            for (var framework : maps(claim(subject.getClaims(), FRAMEWORKS))) {
                addBoolean(values, claim(framework, LEGAL_ADHERENCE));
                rolesOf(framework).forEach(role -> addBoolean(values, claim(role, LEGAL_ADHERENCE)));
            }
        }
        return values;
    }

    private static List<String> idOf(Map<String, Object> node) {
        var ids = new ArrayList<String>();
        addStrings(ids, claim(node, ID));
        addStrings(ids, node.get("@id"));
        return ids;
    }

    private static List<Map<String, Object>> rolesOf(Map<String, Object> node) {
        return maps(claim(node, ROLES));
    }

    private static List<String> types(Object value) {
        var types = new ArrayList<String>();
        for (var role : maps(value)) {
            addStrings(types, claim(role, TYPE));
            addStrings(types, role.get("@type"));
        }
        return types;
    }

    private static void addStrings(List<String> target, Object value) {
        if (value instanceof Collection<?> collection) {
            collection.stream().filter(Objects::nonNull).map(String::valueOf).forEach(target::add);
        } else if (value != null) {
            target.add(String.valueOf(value));
        }
    }

    private static void addBoolean(Set<Boolean> target, Object value) {
        if (value instanceof Boolean bool) {
            target.add(bool);
        } else if (value != null) {
            var text = String.valueOf(value).trim();
            if (text.equalsIgnoreCase("yes") || text.equalsIgnoreCase("true")) {
                target.add(true);
            } else if (text.equalsIgnoreCase("no") || text.equalsIgnoreCase("false")) {
                target.add(false);
            }
        }
    }

    // Nested claim maps keep the compact names from the credential's JSON-LD context; expanded keys also occur.
    private static Object claim(Map<String, Object> map, String name) {
        for (var entry : map.entrySet()) {
            var key = entry.getKey();
            if (key.equals(name) || key.endsWith("#" + name) || key.endsWith("/" + name) || key.endsWith(":" + name)) {
                return entry.getValue();
            }
        }
        return null;
    }

    private static List<Map<String, Object>> maps(Object value) {
        var maps = new ArrayList<Map<String, Object>>();
        if (value instanceof Collection<?> collection) {
            collection.forEach(item -> maps(maps, item));
        } else {
            maps(maps, value);
        }
        return maps;
    }

    @SuppressWarnings("unchecked")
    private static void maps(List<Map<String, Object>> target, Object value) {
        if (value instanceof Map<?, ?> map) {
            target.add((Map<String, Object>) map);
        }
    }
}
