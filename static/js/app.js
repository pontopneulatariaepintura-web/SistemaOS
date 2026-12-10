/* Comportamentos simples do SistemaOS (sem bibliotecas externas). */
(function () {
  "use strict";

  // Menu lateral no celular
  var botaoMenu = document.querySelector("[data-abrir-menu]");
  if (botaoMenu) {
    botaoMenu.addEventListener("click", function () {
      var aberto = document.body.classList.toggle("menu-aberto");
      botaoMenu.setAttribute("aria-expanded", aberto ? "true" : "false");
    });
    document.addEventListener("click", function (evento) {
      if (!document.body.classList.contains("menu-aberto")) return;
      if (evento.target.closest(".menu") || evento.target.closest("[data-abrir-menu]")) return;
      document.body.classList.remove("menu-aberto");
      botaoMenu.setAttribute("aria-expanded", "false");
    });
    document.addEventListener("keydown", function (evento) {
      if (evento.key === "Escape") document.body.classList.remove("menu-aberto");
    });
  }

  // Confirmacao antes de acoes que apagam ou alteram dados: <form data-confirmar="...">
  document.addEventListener("submit", function (evento) {
    var form = evento.target;
    var mensagem = form.getAttribute("data-confirmar");
    if (evento.submitter && evento.submitter.getAttribute("data-confirmar")) {
      mensagem = evento.submitter.getAttribute("data-confirmar");
    }
    if (mensagem && !window.confirm(mensagem)) {
      evento.preventDefault();
      return;
    }
    // Evita envio duplicado por clique duplo
    var botao = evento.submitter;
    if (botao && !botao.hasAttribute("data-sem-trava")) {
      setTimeout(function () { botao.disabled = true; }, 0);
      setTimeout(function () { botao.disabled = false; }, 4000);
    }
  });

  // Placa sempre em maiusculas enquanto digita
  document.querySelectorAll(".input-placa").forEach(function (campo) {
    campo.addEventListener("input", function () {
      var pos = campo.selectionStart;
      campo.value = campo.value.toUpperCase();
      campo.setSelectionRange(pos, pos);
    });
  });

  // Mostra quantas fotos foram escolhidas
  document.querySelectorAll("input[type=file][data-contador]").forEach(function (campo) {
    var aviso = document.getElementById(campo.getAttribute("data-contador"));
    campo.addEventListener("change", function () {
      if (!aviso) return;
      var n = campo.files ? campo.files.length : 0;
      aviso.textContent = n === 0 ? "" : (n === 1 ? "1 foto será anexada ao salvar." : n + " fotos serão anexadas ao salvar.");
    });
  });

  // Leitor de codigo de barras (pistola) na tela de estoque
  var formLeitor = document.querySelector("[data-leitor]");
  if (formLeitor) {
    var campoCodigo = formLeitor.querySelector("input[name=codigo]");
    var focarLeitor = function () {
      var ativo = document.activeElement;
      if (ativo && ["INPUT", "TEXTAREA", "SELECT"].indexOf(ativo.tagName) >= 0 && ativo !== campoCodigo) return;
      campoCodigo.focus();
      campoCodigo.select();
    };
    window.addEventListener("load", focarLeitor);
    document.addEventListener("click", function (evento) {
      if (!evento.target.closest("a, button, input, textarea, select, label")) focarLeitor();
    });

    // A pistola "digita" muito rapido e termina com Enter: captura mesmo sem foco no campo.
    var buffer = "";
    var ultimaTecla = 0;
    document.addEventListener("keydown", function (evento) {
      if (evento.ctrlKey || evento.altKey || evento.metaKey) return;
      var ativo = document.activeElement;
      if (ativo && ["TEXTAREA", "SELECT"].indexOf(ativo.tagName) >= 0) return;
      if (ativo && ativo.tagName === "INPUT" && ativo !== campoCodigo) return;

      var agora = Date.now();
      if (agora - ultimaTecla > 120) buffer = "";
      ultimaTecla = agora;

      if (evento.key === "Enter") {
        var lido = (buffer || campoCodigo.value || "").trim();
        if (lido.length >= 3) {
          evento.preventDefault();
          campoCodigo.value = lido;
          formLeitor.submit();
        }
        buffer = "";
        return;
      }
      if (evento.key.length === 1) buffer += evento.key;
    });
  }
})();

// Navegacao mais rapida: busca a pagina ao passar o mouse/encostar no link
// e mostra uma barra de carregamento ao clicar.
(function () {
  var buscadas = {};
  var proibido = /\/(logout|excluir|zerar|avancar)|xlsx|docx|excel|imprimir|etiqueta|_foto|\/foto/;
  function linkBom(a) {
    if (!a || !a.href || a.target === "_blank" || a.hasAttribute("download")) return false;
    if (a.origin !== location.origin || a.hash && a.pathname === location.pathname) return false;
    return !proibido.test(a.pathname + a.search);
  }
  function prebuscar(a) {
    if (!linkBom(a) || buscadas[a.href]) return;
    buscadas[a.href] = true;
    var l = document.createElement("link");
    l.rel = "prefetch"; l.href = a.href; l.as = "document";
    document.head.appendChild(l);
  }
  var timer;
  document.addEventListener("mouseover", function (e) {
    var a = e.target.closest && e.target.closest("a");
    if (!a) return;
    clearTimeout(timer);
    timer = setTimeout(function () { prebuscar(a); }, 80);
  });
  document.addEventListener("touchstart", function (e) {
    prebuscar(e.target.closest && e.target.closest("a"));
  }, { passive: true });

  var barra = document.createElement("div");
  barra.className = "barra-carregando";
  document.body.appendChild(barra);
  function carregando() { barra.classList.add("ativa"); }
  document.addEventListener("click", function (e) {
    var a = e.target.closest && e.target.closest("a");
    if (a && a.href && a.target !== "_blank" && a.origin === location.origin && !e.ctrlKey && !e.metaKey && !e.shiftKey &&
        !(a.hash && a.pathname === location.pathname) && !/xlsx|docx|excel/.test(a.href)) carregando();
  });
  document.addEventListener("submit", function (e) { if (!e.defaultPrevented && !e.target.target) carregando(); });
  window.addEventListener("pageshow", function () { barra.classList.remove("ativa"); });
})();
