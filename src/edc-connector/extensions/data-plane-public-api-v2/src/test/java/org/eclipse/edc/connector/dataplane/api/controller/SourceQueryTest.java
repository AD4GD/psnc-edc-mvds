package org.eclipse.edc.connector.dataplane.api.controller;

import org.junit.jupiter.api.Test;

import static org.assertj.core.api.Assertions.assertThat;

class SourceQueryTest {

    @Test
    void readsTheQueryOfAUrl() {
        assertThat(SourceQuery.of("http://src/items?a=1&b=2#frag")).isEqualTo("a=1&b=2");
        assertThat(SourceQuery.of("http://src/items#frag?x=1")).isEmpty();
        assertThat(SourceQuery.of("http://src/items")).isEmpty();
        assertThat(SourceQuery.of(null)).isEmpty();
    }

    @Test
    void keepsWhicheverSideHasParameters() {
        assertThat(SourceQuery.merge("", "x=2")).isEqualTo("x=2");
        assertThat(SourceQuery.merge("a=1", "")).isEqualTo("a=1");
        assertThat(SourceQuery.merge("", "")).isEmpty();
    }

    @Test
    void addsTheRequestParametersToTheProviders() {
        assertThat(SourceQuery.merge("a=1", "x=2&y=3")).isEqualTo("a=1&x=2&y=3");
    }

    @Test
    void theProviderWinsForTheSameName() {
        assertThat(SourceQuery.merge("a=1&b=2", "a=9&x=2&a=8")).isEqualTo("a=1&b=2&x=2");
        assertThat(SourceQuery.merge("a%20b=1", "a b=2")).isEqualTo("a%20b=1");
    }
}
