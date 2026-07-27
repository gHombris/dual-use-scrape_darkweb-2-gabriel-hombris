import time
import socket
import requests
from fake_useragent import UserAgent


class Proxy:
    """
    Gerencia uma sessão HTTP roteada pelo proxy SOCKS5 do Tor.

    Responsabilidades:
    - Criar sessões requests pré-configuradas com o proxy local do Tor.
    - Solicitar uma nova identidade ao Tor via Control Port (rotação de IP).
    - Expor um método de requisição com retry automático.
    """

    _NEWNYM_SIGNAL = b"SIGNAL NEWNYM\r\n"
    _MIN_ROTATION_INTERVAL = 10  # Tor exige mínimo de 10s entre rotações

    def __init__(
        self,
        socks_port: int = 9050,
        tor_control_port: int = 9051,
        tor_control_password: str = "password",
    ):
        self._socks_port = socks_port
        self._tor_control_port = tor_control_port
        self._tor_control_password = tor_control_password

        self._user_agent = UserAgent()
        self._session: requests.Session | None = None
        self._last_rotation_ts: float = 0.0

        self._update_session()

    # ------------------------------------------------------------------
    # Gerenciamento de sessão
    # ------------------------------------------------------------------

    def _update_session(self) -> None:
        """Cria uma nova sessão requests roteada pelo SOCKS5 do Tor."""
        if self._session:
            self._session.close()

        session = requests.Session()

        # socks5h → o DNS é resolvido *dentro* do Tor, obrigatório para .onion
        proxy_url = f"socks5h://127.0.0.1:{self._socks_port}"
        session.proxies = {"http": proxy_url, "https": proxy_url}
        session.headers.update({"User-Agent": self._user_agent.random})

        self._session = session

    # ------------------------------------------------------------------
    # Rotação de identidade
    # ------------------------------------------------------------------

    def rotate_identity(self) -> bool:
        """
        Envia SIGNAL NEWNYM ao Tor para obter um novo circuito (novo IP).

        Respeita o intervalo mínimo de 10 segundos exigido pelo Tor.
        Retorna True se a rotação foi bem-sucedida, False em caso de erro.
        """
        elapsed = time.time() - self._last_rotation_ts
        if elapsed < self._MIN_ROTATION_INTERVAL:
            wait = self._MIN_ROTATION_INTERVAL - elapsed
            print(f"[Proxy] Aguardando {wait:.1f}s antes de rotacionar identidade…")
            time.sleep(wait)

        try:
            with socket.create_connection(
                ("127.0.0.1", self._tor_control_port), timeout=5
            ) as ctrl:
                ctrl.sendall(
                    f'AUTHENTICATE "{self._tor_control_password}"\r\n'.encode()
                )
                response = ctrl.recv(1024).decode()
                if not response.startswith("250"):
                    raise ConnectionError(
                        f"Falha na autenticação com o Tor: {response.strip()}"
                    )

                ctrl.sendall(self._NEWNYM_SIGNAL)
                response = ctrl.recv(1024).decode()
                if not response.startswith("250"):
                    raise ConnectionError(
                        f"Tor recusou NEWNYM: {response.strip()}"
                    )

            self._last_rotation_ts = time.time()
            self._update_session()  # novo User-Agent junto com o novo circuito
            print("[Proxy] Nova identidade Tor obtida com sucesso.")
            return True

        except (OSError, ConnectionError) as exc:
            print(f"[Proxy] Erro ao rotacionar identidade: {exc}")
            return False

    # ------------------------------------------------------------------
    # Requisição pública com retry
    # ------------------------------------------------------------------

    def get(
        self,
        url: str,
        retries: int = 3,
        timeout: int = 30,
        rotate_on_fail: bool = True,
    ) -> requests.Response | None:
        """
        Realiza uma requisição GET pelo Tor com retry automático.

        Args:
            url:            URL de destino (suporta .onion e URLs comuns).
            retries:        Número máximo de tentativas.
            timeout:        Timeout por tentativa em segundos.
            rotate_on_fail: Se True, rotaciona identidade antes de cada retry.

        Returns:
            Response em caso de sucesso, None após esgotar as tentativas.
        """
        for attempt in range(1, retries + 1):
            try:
                print(f"[Proxy] Tentativa {attempt}/{retries} -> {url}")
                response = self._session.get(url, timeout=timeout)
                response.raise_for_status()
                return response

            except requests.exceptions.ConnectionError:
                print("[Proxy] Falha de conexão. O Tor está rodando na porta 9050?")
            except requests.exceptions.Timeout:
                print("[Proxy] Timeout. Redes .onion podem ser lentas — normal.")
            except requests.exceptions.HTTPError as exc:
                print(f"[Proxy] Erro HTTP: {exc}")

            if rotate_on_fail and attempt < retries:
                self.rotate_identity()

        print(f"[Proxy] Todas as {retries} tentativas falharam para {url}.")
        return None


# ----------------------------------------------------------------------
# Ponto de entrada para teste rápido
# ----------------------------------------------------------------------
if __name__ == "__main__":
    proxy = Proxy(
        socks_port=9050,
        tor_control_port=9051,
        tor_control_password="password",
    )

    # DuckDuckGo v3 .onion — alvo público e estável para validação
    target = "https://duckduckgogg42xjoc72x3sjasowoarfbgcmvfimaftt6twagswzczad.onion"
    response = proxy.get(target, retries=2, timeout=60)

    if response:
        print(f"\nStatus: {response.status_code}")
        print(f"Primeiros 500 chars:\n{response.text[:500]}")
    else:
        print("Não foi possível alcançar o alvo.")