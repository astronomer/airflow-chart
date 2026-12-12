import pathlib
import re
from subprocess import CalledProcessError

import pytest

from tests import supported_k8s_versions
from tests.utils import get_containers_by_name
from tests.utils.chart import render_chart


def common_pod_manager_test_cases(docs, docs_length, release_name, kind):
    """Test some things that should apply to all apps/v1 pod managers."""
    len(docs) == docs_length
    doc = docs[0]
    assert doc["kind"] == kind
    assert doc["apiVersion"] == "apps/v1"
    assert doc["metadata"]["name"] == release_name


@pytest.mark.parametrize("kube_version", supported_k8s_versions)
class TestAuthSidecar:
    show_only = [
        "templates/dag-deploy/dag-server-auth-sidecar-configmap.yaml",
        "templates/flower/flower-auth-sidecar-configmap.yaml",
        "templates/webserver/webserver-auth-sidecar-configmap.yaml",
        "templates/api-server/api-server-auth-sidecar-configmap.yaml",
    ]

    def test_auth_sidecar_config_defaults(self, kube_version):
        """Test auth sidecar config with defaults"""
        docs = render_chart(kube_version=kube_version, values={}, show_only=self.show_only)
        assert len(docs) == 0

    def test_auth_sidecar_config_enabled_with_celeryexecutor(self, kube_version):
        """Test logging sidecar config with defaults"""
        docs = render_chart(
            kube_version=kube_version,
            values={
                "authSidecar": {"enabled": True},
                "dagDeploy": {"enabled": True},
                "airflow": {"executor": "CeleryExecutor"},
            },
            show_only=[
                "templates/dag-deploy/dag-server-auth-sidecar-configmap.yaml",
                "templates/webserver/webserver-auth-sidecar-configmap.yaml",
                "templates/flower/flower-auth-sidecar-configmap.yaml",
            ],
        )
        assert len(docs) == 3

    def test_auth_sidecar_config_enabled_with_kubernetesexecutor(self, kube_version):
        """Test logging sidecar config with defaults"""
        docs = render_chart(
            kube_version=kube_version,
            values={"authSidecar": {"enabled": True}, "dagDeploy": {"enabled": True}},
            show_only=[
                "templates/dag-deploy/dag-server-auth-sidecar-configmap.yaml",
                "templates/webserver/webserver-auth-sidecar-configmap.yaml",
                "templates/flower/flower-auth-sidecar-configmap.yaml",
            ],
        )
        assert len(docs) == 2

    def test_auth_sidecar_config_enabled_with_airflow3_apiserver_defaults(self, kube_version):
        """Test auth sidecar config with Airflow 3.x API server"""
        docs = render_chart(
            kube_version=kube_version,
            values={
                "authSidecar": {"enabled": True},
                "airflow": {"airflowVersion": "3.0.0"},
                "platform": {"houstonAuthServiceEndpointUrl": "https://houston./v1/authorization"},
            },
            show_only=[
                "templates/api-server/api-server-auth-sidecar-configmap.yaml",
            ],
        )
        assert len(docs) == 1

        doc = docs[0]
        assert doc["kind"] == "ConfigMap"
        assert doc["apiVersion"] == "v1"
        assert doc["metadata"]["name"] == "release-name-api-server-nginx-conf"
        assert doc["metadata"]["labels"]["component"] == "api-server"
        assert "nginx.conf" in doc["data"]

        nginx_conf = pathlib.Path("tests/chart/test_data/api-server-auth-sidecar-nginx.conf").read_text()
        assert nginx_conf in docs[0]["data"]["nginx.conf"]

    def test_auth_sidecar_config_enabled_with_airflow3_apiserver_with_auth_cache(self, kube_version):
        """Test auth sidecar config with Airflow 3.x API server"""
        docs = render_chart(
            kube_version=kube_version,
            values={
                "authSidecar": {"enabled": True, "authCache": {"enabled": True}},
                "airflow": {"airflowVersion": "3.0.0"},
                "platform": {"houstonAuthServiceEndpointUrl": "https://houston./v1/authorization"},
            },
            show_only=[
                "templates/api-server/api-server-auth-sidecar-configmap.yaml",
            ],
        )
        assert len(docs) == 1

        doc = docs[0]
        assert doc["kind"] == "ConfigMap"
        assert doc["apiVersion"] == "v1"
        assert doc["metadata"]["name"] == "release-name-api-server-nginx-conf"
        assert doc["metadata"]["labels"]["component"] == "api-server"
        assert "nginx.conf" in doc["data"]

        nginx_conf = pathlib.Path("tests/chart/test_data/api-server-auth-sidecar-nginx-cache.conf").read_text()
        assert nginx_conf in docs[0]["data"]["nginx.conf"]

    def test_auth_sidecar_config_not_enabled_with_airflow2_apiserver(self, kube_version):
        """Test auth sidecar config is not generated for Airflow 2.x"""
        docs = render_chart(
            kube_version=kube_version,
            values={
                "authSidecar": {"enabled": True},
                "airflow": {"airflowVersion": "2.9.0"},
            },
            show_only=[
                "templates/api-server/api-server-auth-sidecar-configmap.yaml",
            ],
        )
        assert len(docs) == 0

    def test_webserver_auth_sidecar_config_not_enabled_with_airflow3(self, kube_version):
        """Test webserver auth sidecar config is not generated for Airflow 3.x"""
        docs = render_chart(
            kube_version=kube_version,
            values={
                "authSidecar": {"enabled": True},
                "airflow": {"airflowVersion": "3.0.0"},
            },
            show_only=[
                "templates/webserver/webserver-auth-sidecar-configmap.yaml",
            ],
        )
        assert len(docs) == 0

    def test_auth_sidecar_config_with_dag_server_enabled(self, kube_version):
        """Test logging sidecar config with defaults"""
        resources = {
            "requests": {"cpu": 99.9, "memory": "777Mi"},
            "limits": {"cpu": 66.6, "memory": "888Mi"},
        }

        volumeMounts = [
            {
                "mountPath": "/etc/nginx/nginx.conf",
                "name": "nginx-sidecar-conf",
                "subPath": "nginx.conf",
            },
            {
                "mountPath": "/var/lib/nginx/tmp",
                "name": "nginx-tmp",
            },
        ]

        authSidecarServicePorts = {
            "name": "auth-proxy",
            "port": 8084,
            "protocol": "TCP",
            "targetPort": 8084,
        }

        docs = render_chart(
            kube_version=kube_version,
            values={
                "authSidecar": {"enabled": True, "resources": resources},
                "dagDeploy": {"enabled": True},
                "platform": {"houstonAuthServiceEndpointUrl": "https://houston./v1/authorization"},
            },
            show_only=[
                "templates/dag-deploy/dag-server-statefulset.yaml",
                "templates/dag-deploy/dag-server-service.yaml",
                "templates/dag-deploy/dag-server-auth-sidecar-configmap.yaml",
            ],
        )

        common_pod_manager_test_cases(docs, 3, "release-name-dag-server", "StatefulSet")
        c_by_name = get_containers_by_name(docs[0])
        assert c_by_name["auth-proxy"]["resources"] == resources
        for volume_mount in volumeMounts:
            assert volume_mount in c_by_name["auth-proxy"]["volumeMounts"]

        assert docs[1]["kind"] == "Service"
        assert docs[1]["apiVersion"] == "v1"
        assert docs[1]["metadata"]["name"] == "release-name-dag-server"
        assert authSidecarServicePorts in docs[1]["spec"]["ports"]

        nginx_conf = pathlib.Path("tests/chart/test_data/dag-server-auth-sidecar-nginx.conf").read_text()
        assert nginx_conf in docs[2]["data"]["nginx.conf"]

    def test_auth_sidecar_config_with_dag_server_enabled_with_auth_cache(self, kube_version):
        """Test logging sidecar config with auth cache enabled"""

        docs = render_chart(
            kube_version=kube_version,
            values={
                "authSidecar": {"enabled": True, "authCache": {"enabled": True}},
                "dagDeploy": {"enabled": True},
                "platform": {"houstonAuthServiceEndpointUrl": "https://houston./v1/authorization"},
            },
            show_only=[
                "templates/dag-deploy/dag-server-auth-sidecar-configmap.yaml",
            ],
        )

        nginx_conf = pathlib.Path("tests/chart/test_data/dag-server-auth-sidecar-nginx-cache.conf").read_text()
        assert nginx_conf in docs[0]["data"]["nginx.conf"]

    def test_auth_sidecar_security_context_with_dag_server_enabled(self, kube_version):
        """Test auth sidecar security context overrides"""
        securityContext = {
            "allowPrivilegeEscalation": False,
            "runAsNonRoot": True,
            "blahBlah": "kitty cat",
        }

        docs = render_chart(
            kube_version=kube_version,
            values={
                "authSidecar": {"enabled": True, "securityContext": securityContext},
                "dagDeploy": {"enabled": True},
            },
            show_only=[
                "templates/dag-deploy/dag-server-statefulset.yaml",
            ],
        )

        common_pod_manager_test_cases(docs, 1, "release-name-dag-server", "StatefulSet")
        c_by_name = get_containers_by_name(docs[0])
        assert c_by_name["auth-proxy"]["securityContext"] == {
            **securityContext,
            "readOnlyRootFilesystem": True,
            "capabilities": {"drop": ["ALL"]},
        }

    def test_auth_sidecar_resources_with_dag_server_enabled(self, kube_version):
        """Test auth sidecar resource overrides"""
        resources = {
            "requests": {"cpu": 99.9, "memory": "777Mi"},
            "limits": {"cpu": 66.6, "memory": "888Mi"},
        }

        docs = render_chart(
            kube_version=kube_version,
            values={
                "authSidecar": {"enabled": True, "resources": resources},
                "dagDeploy": {"enabled": True},
            },
            show_only=[
                "templates/dag-deploy/dag-server-statefulset.yaml",
            ],
        )

        common_pod_manager_test_cases(docs, 1, "release-name-dag-server", "StatefulSet")
        c_by_name = get_containers_by_name(docs[0])
        assert c_by_name["auth-proxy"]["resources"] == resources

    @pytest.mark.parametrize("auth_cache_enabled", [True, False])
    def test_auth_sidecar_config_with_git_sync_server_enabled(self, kube_version, auth_cache_enabled):
        """Test the git-sync relay auth sidecar config, which authCache leaves alone.

        The relay sidecar proxies webhooks straight to the relay, with no Houston auth subrequest. The
        cache key has no path, so caching there served one path's answer for another.
        """
        resources = {
            "requests": {"cpu": 99.9, "memory": "777Mi"},
            "limits": {"cpu": 66.6, "memory": "888Mi"},
        }

        volumeMounts = [
            {
                "mountPath": "/etc/nginx/nginx.conf",
                "name": "nginx-sidecar-conf",
                "subPath": "nginx.conf",
            },
            {
                "mountPath": "/var/lib/nginx/tmp",
                "name": "nginx-tmp",
            },
        ]

        authSidecarServicePorts = {
            "name": "auth-proxy",
            "port": 8084,
            "protocol": "TCP",
            "targetPort": 8084,
        }

        docs = render_chart(
            kube_version=kube_version,
            values={
                "gitSyncRelay": {"enabled": True, "repoFetchMode": "webhook"},
                "authSidecar": {"enabled": True, "resources": resources, "authCache": {"enabled": auth_cache_enabled}},
            },
            show_only=[
                "templates/git-sync-relay/git-sync-relay-deployment.yaml",
                "templates/git-sync-relay/git-sync-relay-service.yaml",
                "templates/git-sync-relay/git-sync-relay-auth-sidecar-configmap.yaml",
            ],
        )

        common_pod_manager_test_cases(docs, 3, "release-name-git-sync-relay", "Deployment")
        c_by_name = get_containers_by_name(docs[0])
        assert c_by_name["auth-proxy"]["resources"] == resources
        for volume_mount in volumeMounts:
            assert volume_mount in c_by_name["auth-proxy"]["volumeMounts"]

        assert docs[1]["kind"] == "Service"
        assert docs[1]["apiVersion"] == "v1"
        assert docs[1]["metadata"]["name"] == "release-name-git-sync-relay"
        assert authSidecarServicePorts in docs[1]["spec"]["ports"]

        nginx_conf = pathlib.Path("tests/chart/test_data/git-sync-relay-auth-sidecar-nginx.conf").read_text()
        assert nginx_conf in docs[2]["data"]["nginx.conf"]
        assert "proxy_cache" not in docs[2]["data"]["nginx.conf"]

    @pytest.mark.parametrize(
        "duration,expected_directives",
        [
            (None, ["proxy_cache_valid 200 15m;", "proxy_cache_valid 401 403 1m;"]),
            ("200 5s, 202 5s", ["proxy_cache_valid 200 5s;", "proxy_cache_valid 202 5s;"]),
            ("200 15m", ["proxy_cache_valid 200 15m;"]),
            (" 200 5s , , 401 403 1m , ", ["proxy_cache_valid 200 5s;", "proxy_cache_valid 401 403 1m;"]),
        ],
    )
    def test_auth_sidecar_auth_cache_duration_clauses(self, kube_version, duration, expected_directives):
        """Test authCache.duration splits comma-separated clauses into separate proxy_cache_valid directives"""
        auth_cache = {"enabled": True}
        if duration is not None:
            auth_cache["duration"] = duration

        docs = render_chart(
            kube_version=kube_version,
            values={"authSidecar": {"enabled": True, "authCache": auth_cache}},
            show_only=["templates/webserver/webserver-auth-sidecar-configmap.yaml"],
        )
        assert len(docs) == 1
        directives = re.findall(r"proxy_cache_valid\b[^\n]*", docs[0]["data"]["nginx.conf"])
        assert directives == expected_directives

    @pytest.mark.parametrize("duration", ["", " , , "])
    def test_auth_sidecar_auth_cache_refuses_a_duration_with_no_clauses(self, kube_version, duration):
        """Test an enabled cache with no duration clause fails the render, since nginx would cache nothing"""
        with pytest.raises(CalledProcessError) as error:
            render_chart(
                kube_version=kube_version,
                values={"authSidecar": {"enabled": True, "authCache": {"enabled": True, "duration": duration}}},
                show_only=["templates/webserver/webserver-auth-sidecar-configmap.yaml"],
            )
        assert "authSidecar.authCache.duration needs at least one" in error.value.stderr.decode()

    @pytest.mark.parametrize(
        "key,expected_key",
        [
            (None, "$http_authorization|$http_cookie|$host"),
            ("$cookie__session", "$http_authorization|$cookie__session"),
        ],
    )
    @pytest.mark.parametrize(
        "template,extra_values",
        [
            ("templates/webserver/webserver-auth-sidecar-configmap.yaml", {}),
            ("templates/api-server/api-server-auth-sidecar-configmap.yaml", {"airflow": {"airflowVersion": "3.0.0"}}),
            ("templates/dag-deploy/dag-server-auth-sidecar-configmap.yaml", {"dagDeploy": {"enabled": True}}),
            ("templates/flower/flower-auth-sidecar-configmap.yaml", {"airflow": {"executor": "CeleryExecutor"}}),
        ],
    )
    def test_auth_sidecar_auth_cache_keys_on_the_credential(self, kube_version, key, expected_key, template, extra_values):
        """Test the cache key always starts with Authorization, and a request with no credential skips the cache.

        Houston reads Authorization before the cookie. A key without it gave every token client and every
        anonymous request the same cached answer.
        """
        auth_cache = {"enabled": True}
        if key is not None:
            auth_cache["key"] = key
        docs = render_chart(
            kube_version=kube_version,
            values={"authSidecar": {"enabled": True, "authCache": auth_cache}, **extra_values},
            show_only=[template],
        )
        assert len(docs) == 1
        nginx_conf = docs[0]["data"]["nginx.conf"]

        assert re.findall(r"proxy_cache_key\s[^\n]*", nginx_conf) == [f'proxy_cache_key "{expected_key}";']
        assert re.search(r'map "\$http_authorization\$http_cookie" \$auth_cache_skip \{\s*default 0;\s*""\s+1;\s*\}', nginx_conf)
        assert re.findall(r"proxy_cache_bypass \$auth_cache_skip;", nginx_conf) == ["proxy_cache_bypass $auth_cache_skip;"]
        assert re.findall(r"proxy_no_cache \$auth_cache_skip;", nginx_conf) == ["proxy_no_cache $auth_cache_skip;"]

    @pytest.mark.parametrize("auth_cache_enabled,expected_value", [(True, "on"), (False, "off")])
    @pytest.mark.parametrize(
        "template,extra_values",
        [
            ("templates/webserver/webserver-auth-sidecar-configmap.yaml", {}),
            ("templates/api-server/api-server-auth-sidecar-configmap.yaml", {"airflow": {"airflowVersion": "3.0.0"}}),
            ("templates/dag-deploy/dag-server-auth-sidecar-configmap.yaml", {"dagDeploy": {"enabled": True}}),
            ("templates/flower/flower-auth-sidecar-configmap.yaml", {"airflow": {"executor": "CeleryExecutor"}}),
        ],
    )
    def test_auth_sidecar_auth_location_single_proxy_buffering_directive(
        self, kube_version, auth_cache_enabled, expected_value, template, extra_values
    ):
        """Test location = /auth emits exactly one proxy_buffering directive whether authCache is enabled or not"""
        values = {
            "authSidecar": {"enabled": True, "authCache": {"enabled": auth_cache_enabled}},
            **extra_values,
        }
        docs = render_chart(kube_version=kube_version, values=values, show_only=[template])
        assert len(docs) == 1

        match = re.search(r"location\s+=\s+/auth\s*\{([^}]*)\}", docs[0]["data"]["nginx.conf"])
        assert match is not None
        buffering_directives = re.findall(r"proxy_buffering\s+(on|off);", match.group(1))
        assert buffering_directives == [expected_value]
