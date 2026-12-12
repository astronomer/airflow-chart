import re

import pytest

from tests import supported_k8s_versions
from tests.utils.chart import render_chart

tls_secret_name = "astronomer-tls"

# ingress-nginx's validator for the auth-cache-key annotation (parser.NGINXVariable).
INGRESS_NGINX_AUTH_CACHE_KEY = re.compile(r"^[A-Za-z0-9\-\_\$\{\}]*$")


def expand_nginx_variables(template, variables):
    """Expand $name and ${name} the way nginx does, with an unset variable empty."""
    return re.sub(r"\$(?:\{(\w+)\}|(\w+))", lambda m: variables.get(m.group(1) or m.group(2), ""), template)


@pytest.mark.parametrize("kube_version", supported_k8s_versions)
class TestIngress:
    def test_airflow_ingress_defaults(self, kube_version):
        """Test airflow ingress with defaults - KubernetesExecutor."""
        docs = render_chart(
            kube_version=kube_version,
            show_only="templates/ingress.yaml",
            values={"ingress": {"enabled": True, "baseDomain": "example.com"}},
        )
        assert len(docs) == 1
        doc = docs[0]
        assert "Ingress" == doc["kind"]
        assert "networking.k8s.io/v1" == doc["apiVersion"]
        assert "/release-name/airflow" == docs[0]["spec"]["rules"][0]["http"]["paths"][0]["path"]
        assert "tls" not in doc["spec"]

    def test_airflow_ingress_tls_secret_overrides(self, kube_version):
        """Test airflow ingress and tls secret overrides with KubernetesExecutor."""
        docs = render_chart(
            kube_version=kube_version,
            show_only="templates/ingress.yaml",
            values={"ingress": {"enabled": True, "baseDomain": "example.com", "tlsSecretName": tls_secret_name}},
        )
        assert len(docs) == 1
        doc = docs[0]
        assert "Ingress" == doc["kind"]
        assert "networking.k8s.io/v1" == doc["apiVersion"]
        assert "/release-name/airflow" == doc["spec"]["rules"][0]["http"]["paths"][0]["path"]
        assert tls_secret_name == doc["spec"]["tls"][0]["secretName"]

    def test_airflow_ingress_with_celery_executor(self, kube_version):
        """Test airflow ingress with CeleryExecutor."""
        docs = render_chart(
            kube_version=kube_version,
            show_only="templates/ingress.yaml",
            values={
                "airflow": {"executor": "CeleryExecutor"},
                "ingress": {"enabled": True, "baseDomain": "example.com"},
            },
        )
        assert len(docs) == 2

        doc = docs[0]
        assert "Ingress" == doc["kind"]
        assert "networking.k8s.io/v1" == doc["apiVersion"]
        assert "/release-name/airflow" == doc["spec"]["rules"][0]["http"]["paths"][0]["path"]
        assert "tls" not in doc["spec"]

        doc = docs[1]
        assert "Ingress" == doc["kind"]
        assert "networking.k8s.io/v1" == doc["apiVersion"]
        assert "/release-name/flower/" == doc["spec"]["rules"][0]["http"]["paths"][0]["path"]
        assert "tls" not in doc["spec"]

    def test_airflow_ingress_with_celery_executor_with_tls_overides(self, kube_version):
        """Test airflow ingress and tls secret overrides with CeleryExecutor."""
        docs = render_chart(
            kube_version=kube_version,
            show_only="templates/ingress.yaml",
            values={
                "airflow": {"executor": "CeleryExecutor"},
                "ingress": {"enabled": True, "baseDomain": "example.com", "tlsSecretName": tls_secret_name},
            },
        )
        assert len(docs) == 2

        doc = docs[0]
        assert "Ingress" == doc["kind"]
        assert "networking.k8s.io/v1" == doc["apiVersion"]
        assert "/release-name/airflow" == doc["spec"]["rules"][0]["http"]["paths"][0]["path"]
        assert tls_secret_name == doc["spec"]["tls"][0]["secretName"]

        doc = docs[1]
        assert "Ingress" == doc["kind"]
        assert "networking.k8s.io/v1" == doc["apiVersion"]
        assert "/release-name/flower/" == doc["spec"]["rules"][0]["http"]["paths"][0]["path"]
        assert tls_secret_name == doc["spec"]["tls"][0]["secretName"]

    def test_airflow_ingress_with_dag_server(self, kube_version):
        """Test airflow ingress with DagServer."""
        docs = render_chart(
            kube_version=kube_version,
            show_only="templates/dag-deploy/dag-server-ingress.yaml",
            values={
                "ingress": {"baseDomain": "example.com", "enabled": True},
                "dagDeploy": {"enabled": True},
            },
        )

        assert len(docs) == 1
        assert docs[0]["metadata"]["name"] == "release-name-dag-server-ingress"
        rule_0 = docs[0]["spec"]["rules"][0]
        assert rule_0["http"]["paths"][0]["path"] == "/release-name/dags/(upload|downloads|healthz)(/.*)?"
        assert rule_0["host"] == "deployments.example.com"
        assert "tls" not in docs[0]["spec"]

    def test_airflow_ingress_with_dag_server_ingress_annotation_and_tls_secret(self, kube_version):
        """Test airflow ingress annotation and tls secret with DagServer."""

        ingressAnnotations = {
            "kubernetes.io/ingress.class": "default",
            "nginx.ingress.kubernetes.io/auth-cache-key": "$http_cookie",
            "nginx.ingress.kubernetes.io/auth-cache-duration": "200 15m, 401 403 1m",
        }
        docs = render_chart(
            kube_version=kube_version,
            show_only="templates/dag-deploy/dag-server-ingress.yaml",
            values={
                "ingress": {
                    "enabled": True,
                    "baseDomain": "example.com",
                    "dagServerAnnotations": ingressAnnotations,
                    "tlsSecretName": tls_secret_name,
                },
                "dagDeploy": {"enabled": True},
            },
        )

        assert len(docs) == 1

        assert docs[0]["metadata"]["name"] == "release-name-dag-server-ingress"
        rule_0 = docs[0]["spec"]["rules"][0]
        assert rule_0["http"]["paths"][0]["path"] == "/release-name/dags/(upload|downloads|healthz)(/.*)?"
        assert rule_0["host"] == "deployments.example.com"

        assert ingressAnnotations == docs[0]["metadata"]["annotations"]
        assert docs[0]["spec"]["tls"][0]["secretName"] == tls_secret_name

    @pytest.mark.parametrize(
        "key,expected_key",
        [
            (None, "${http_authorization}_$http_cookie"),
            ("$cookie__session", "${http_authorization}_$cookie__session"),
        ],
    )
    @pytest.mark.parametrize(
        "template,annotations_value,component",
        [
            ("templates/ingress.yaml", "webserverAnnotations", "airflow-ingress"),
            ("templates/ingress.yaml", "flowerAnnotations", "flower-ingress"),
            ("templates/dag-deploy/dag-server-ingress.yaml", "dagServerAnnotations", "dag-server-ingress"),
        ],
    )
    def test_airflow_ingress_auth_cache_keys_on_authorization(
        self, kube_version, key, expected_key, template, annotations_value, component
    ):
        """Test the ingress-nginx auth cache key always starts with Authorization, next to the other annotations."""
        auth_cache = {"enabled": True}
        if key is not None:
            auth_cache["key"] = key
        docs = render_chart(
            kube_version=kube_version,
            show_only=template,
            values={
                "airflow": {"executor": "CeleryExecutor"},
                "ingress": {
                    "enabled": True,
                    "baseDomain": "example.com",
                    "authCache": auth_cache,
                    annotations_value: {"kubernetes.io/ingress.class": "default"},
                },
                "dagDeploy": {"enabled": True},
            },
        )
        (doc,) = (d for d in docs if d["metadata"]["labels"]["component"] == component)
        assert doc["metadata"]["annotations"] == {
            "kubernetes.io/ingress.class": "default",
            "nginx.ingress.kubernetes.io/auth-cache-key": expected_key,
            "nginx.ingress.kubernetes.io/auth-cache-duration": "200 15m, 401 403 1m",
        }

    def test_airflow_ingress_auth_cache_key_tells_the_headers_apart(self, kube_version):
        """Test a token sent in Authorization and the same token sent as the cookie get separate cache entries.

        With no separator both expanded to the same key, so a request whose Cookie header held another
        caller's token got that caller's cached answer, though Houston only reads its own session cookie.
        """
        docs = render_chart(
            kube_version=kube_version,
            show_only="templates/ingress.yaml",
            values={
                "ingress": {
                    "enabled": True,
                    "baseDomain": "example.com",
                    "authCache": {"enabled": True},
                    "webserverAnnotations": {
                        "nginx.ingress.kubernetes.io/auth-url": "https://houston.example.com/v1/authorization"
                    },
                },
            },
        )
        (doc,) = docs
        key = doc["metadata"]["annotations"]["nginx.ingress.kubernetes.io/auth-cache-key"]
        assert INGRESS_NGINX_AUTH_CACHE_KEY.match(key)

        requests = [
            {},
            {"http_authorization": "Bearer T"},
            {"http_cookie": "Bearer T"},
            {"http_authorization": "Bearer U"},
            {"http_cookie": "_session=T"},
            {"http_authorization": "Bearer T", "http_cookie": "_session=T"},
        ]
        keys = [expand_nginx_variables(key, headers) for headers in requests]
        assert len(set(keys)) == len(keys)

    def test_airflow_ingress_global_base_domain_dual_hosts(self, kube_version):
        """CP HA: globalBaseDomain adds a parallel host rule + TLS SAN per component."""
        docs = render_chart(
            kube_version=kube_version,
            show_only=["templates/ingress.yaml", "templates/dag-deploy/dag-server-ingress.yaml"],
            values={
                "airflow": {"executor": "CeleryExecutor"},
                "ingress": {
                    "enabled": True,
                    "baseDomain": "dp1.cp1.example.com",
                    "globalBaseDomain": "dp1.cp.example.com",
                    "tlsSecretName": tls_secret_name,
                },
                "dagDeploy": {"enabled": True},
            },
        )
        # webserver, flower , dag-server
        assert len(docs) == 3

        webserver = docs[0]
        assert [r["host"] for r in webserver["spec"]["rules"]] == [
            "deployments.dp1.cp1.example.com",
            "release-name-airflow.dp1.cp1.example.com",
            "deployments.dp1.cp.example.com",
            "release-name-airflow.dp1.cp.example.com",
        ]
        assert "deployments.dp1.cp.example.com" in webserver["spec"]["tls"][0]["hosts"]
        assert "release-name-airflow.dp1.cp.example.com" in webserver["spec"]["tls"][0]["hosts"]

        flower = docs[1]
        flower_hosts = [r["host"] for r in flower["spec"]["rules"]]
        assert "deployments.dp1.cp.example.com" in flower_hosts
        assert "release-name-flower.dp1.cp.example.com" in flower_hosts
        assert "release-name-flower.dp1.cp.example.com" in flower["spec"]["tls"][0]["hosts"]

        dag_server = docs[2]
        assert [r["host"] for r in dag_server["spec"]["rules"]] == [
            "deployments.dp1.cp1.example.com",
            "deployments.dp1.cp.example.com",
        ]
        assert "deployments.dp1.cp.example.com" in dag_server["spec"]["tls"][0]["hosts"]

    def test_airflow_ingress_no_global_base_domain_single_host(self, kube_version):
        """Without globalBaseDomain, only the per-CP hosts are emitted (unchanged)."""
        docs = render_chart(
            kube_version=kube_version,
            show_only="templates/ingress.yaml",
            values={"ingress": {"enabled": True, "baseDomain": "dp1.cp1.example.com"}},
        )
        assert len(docs) == 1
        hosts = [r["host"] for r in docs[0]["spec"]["rules"]]
        assert hosts == [
            "deployments.dp1.cp1.example.com",
            "release-name-airflow.dp1.cp1.example.com",
        ]
        assert all("dp1.cp.example.com" not in h for h in hosts)

    def test_git_sync_relay_ingress_without_tls(self, kube_version):
        """Test git-sync-relay ingress has no TLS block when tlsSecretName is not set."""
        docs = render_chart(
            kube_version=kube_version,
            show_only="templates/git-sync-relay/git-sync-relay-ingress.yaml",
            values={
                "gitSyncRelay": {"enabled": True, "repoFetchMode": "webhook"},
                "ingress": {"baseDomain": "example.com", "enabled": True},
            },
        )
        assert len(docs) == 1
        doc = docs[0]
        assert "Ingress" == doc["kind"]
        assert doc["metadata"]["name"] == "release-name-git-sync-relay-ingress"
        assert "tls" not in doc["spec"]

    def test_git_sync_relay_ingress_with_tls(self, kube_version):
        """Test git-sync-relay ingress has TLS block when tlsSecretName is set."""
        docs = render_chart(
            kube_version=kube_version,
            show_only="templates/git-sync-relay/git-sync-relay-ingress.yaml",
            values={
                "gitSyncRelay": {"enabled": True, "repoFetchMode": "webhook"},
                "ingress": {"baseDomain": "example.com", "tlsSecretName": tls_secret_name, "enabled": True},
            },
        )
        assert len(docs) == 1
        doc = docs[0]
        assert "Ingress" == doc["kind"]
        assert doc["metadata"]["name"] == "release-name-git-sync-relay-ingress"
        assert doc["spec"]["tls"][0]["secretName"] == tls_secret_name
        assert "deployments.example.com" in doc["spec"]["tls"][0]["hosts"]
