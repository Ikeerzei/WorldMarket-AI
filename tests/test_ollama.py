import json
from unittest import TestCase
from unittest.mock import patch

import requests

from ai import ollama_client
from ai.ollama_client import consultar_modelo, objeto, opcion, texto


FORMATO = objeto({"nivel": opcion("Alta", "Baja"), "frase": texto(40)})


def respuesta_http(contenido, estado=200):
    respuesta = requests.Response()
    respuesta.status_code = estado
    respuesta.url = "http://127.0.0.1:11434/api/chat"
    respuesta._content = contenido if isinstance(contenido, bytes) else json.dumps(contenido).encode()
    return respuesta


def respuesta_modelo(resultado, **datos):
    return respuesta_http({"message": {"content": json.dumps(resultado)}, **datos})


class PruebasCliente(TestCase):
    def setUp(self):
        modelo = patch.object(ollama_client, "OLLAMA_MODEL", "qwen3:8b")
        modelo.start()
        self.addCleanup(modelo.stop)

    def consultar(self, **mock):
        with patch.object(requests.Session, "post", autospec=True, **mock) as post:
            resultado = consultar_modelo("Prueba", "Reglas", "Datos", FORMATO, respuesta_maxima=100)
        return resultado, post.call_args

    def test_envia_una_peticion_local_que_no_admite_recortes(self):
        valida = {"nivel": "Alta", "frase": "Texto correcto."}
        resultado, llamada = self.consultar(return_value=respuesta_modelo(valida, done=True))
        self.assertEqual(resultado, valida)
        self.assertFalse(llamada.args[0].trust_env)
        self.assertFalse(llamada.kwargs["allow_redirects"])
        peticion = llamada.kwargs["json"]
        self.assertIs(peticion["truncate"], False)
        self.assertIs(peticion["shift"], False)
        self.assertIs(peticion["think"], False)
        self.assertEqual(peticion["options"]["num_ctx"], 8192)
        self.assertEqual(peticion["options"]["num_predict"], 100)
        self.assertEqual([m["content"] for m in peticion["messages"]], ["Reglas", "Datos"])

    def test_distingue_cada_tipo_de_fallo(self):
        correcta = {"nivel": "Alta", "frase": "Bien."}
        for mock, esperado in (
            ({"side_effect": requests.ConnectionError(ConnectionRefusedError())}, ollama_client.OllamaNoDisponible),
            ({"side_effect": requests.ConnectionError(ConnectionResetError())}, ollama_client.OllamaComunicacion),
            ({"side_effect": requests.ConnectTimeout()}, ollama_client.OllamaTiempoAgotado),
            ({"return_value": respuesta_http({"error": "model 'qwen3:8b' not found"}, 404)}, ollama_client.OllamaModeloNoDisponible),
            ({"return_value": respuesta_http({"error": "ruta ausente"}, 404)}, ollama_client.OllamaComunicacion),
            ({"return_value": respuesta_http({"error": "request exceeds the available context size"}, 400)},
             ollama_client.OllamaContextoExcedido),
            ({"return_value": respuesta_http({"error": "invalid format"}, 400)}, ollama_client.OllamaComunicacion),
            ({"return_value": respuesta_http(b"no es JSON")}, ollama_client.OllamaRespuestaInvalida),
            ({"return_value": respuesta_modelo(correcta, done_reason="length")}, ollama_client.OllamaRespuestaIncompleta),
            ({"return_value": respuesta_modelo({"nivel": "Otra", "frase": "Mal."})}, ollama_client.OllamaRespuestaInvalida),
            ({"return_value": respuesta_modelo({"nivel": "Alta"})}, ollama_client.OllamaRespuestaInvalida),
        ):
            with self.subTest(esperado=esperado.__name__), self.assertRaises(esperado):
                self.consultar(**mock)

    def test_sin_modelo_configurado_no_se_envia_nada(self):
        with patch.object(ollama_client, "OLLAMA_MODEL", ""), patch.object(requests.Session, "post") as post:
            with self.assertRaises(ollama_client.OllamaSinConfigurar):
                consultar_modelo("Prueba", "Reglas", "Datos", FORMATO, respuesta_maxima=100)
        post.assert_not_called()
