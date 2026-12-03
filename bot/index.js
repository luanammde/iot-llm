const fs = require('fs');
const path = require('path');
require('dotenv').config({ path: path.resolve(__dirname, '../.env') });

const { Client, LocalAuth } = require('whatsapp-web.js');
const qrcode = require('qrcode-terminal');
const mqtt = require('mqtt');

const authorizedList = (process.env.AUTHORIZED || '')
  .split(',')
  .map((s) => s.trim())
  .filter(Boolean);

const botSentIds = new Set();
const sentTimestamps = [];
const MAX_MSGS_PER_MIN = 8;

function canSendMessage() {
  const now = Date.now();
  while (sentTimestamps.length > 0 && now - sentTimestamps[0] > 60000) {
    sentTimestamps.shift();
  }
  if (sentTimestamps.length >= MAX_MSGS_PER_MIN) {
    return false;
  }
  sentTimestamps.push(now);
  return true;
}

const mqttUrl = `mqtt://${process.env.MQTT_HOST}:${process.env.MQTT_PORT || 1883}`;
const mqttClient = mqtt.connect(mqttUrl, {
  username: process.env.MQTT_USER,
  password: process.env.MQTT_PASS,
});

mqttClient.on('connect', () => {
  console.log('Conectado ao broker MQTT em', mqttUrl);
  mqttClient.subscribe('bot/saida', (err) => {
    if (!err) console.log('Escutando o tópico bot/saida');
  });
});

mqttClient.on('error', (err) => {
  console.error('Erro na conexão MQTT:', err.message);
});

const systemChrome = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const puppeteerConfig = {
  headless: true,
  args: ['--no-sandbox', '--disable-setuid-sandbox'],
};
if (fs.existsSync(systemChrome)) {
  puppeteerConfig.executablePath = systemChrome;
}

const client = new Client({
  authStrategy: new LocalAuth({ dataPath: path.resolve(__dirname, '.wwebjs_auth') }),
  puppeteer: puppeteerConfig,
});

client.on('loading_screen', (percent, message) => {
  console.log(`Carregando WhatsApp Web: ${percent}% - ${message}`);
});

client.on('authenticated', () => {
  console.log('Sessão autenticada! Aguardando inicialização do chat...');
});

client.on('auth_failure', (msg) => {
  console.error('Falha na autenticação do WhatsApp:', msg);
});

client.on('qr', (qr) => {
  console.log('\nEscaneie o QR Code abaixo no seu WhatsApp (Dispositivos conectados):\n');
  qrcode.generate(qr, { small: true });
});

client.on('ready', () => {
  console.log('Bot WhatsApp conectado e pronto!');
  if (authorizedList.length === 0) {
    console.log('Modo descoberta: abra o chat "Você" no seu WhatsApp e envie "oi".');
  } else {
    console.log('Chat próprio autorizado:', authorizedList);
  }
});

client.on('message_create', async (msg) => {
  if (botSentIds.has(msg.id._serialized)) {
    botSentIds.delete(msg.id._serialized);
    return;
  }
  if (msg.body.startsWith('🤖 ') || msg.body.startsWith('⚠️')) return;

  if (!msg.fromMe) {
    if (!msg.from.endsWith('@g.us') && msg.from !== 'status@broadcast') {
      console.log(`[IGNORADO] Mensagem de outro número (${msg.from}) descartada: não autorizado`);
    }
    return;
  }
  if (msg.from.endsWith('@g.us') || msg.to.endsWith('@g.us')) return;

  if (authorizedList.length === 0) {
    console.log(`[DESCOBERTA] Seu ID de chat próprio é: ${msg.to} | Mensagem: "${msg.body}"`);
    return;
  }

  if (!authorizedList.includes(msg.to)) return;

  console.log(`[ENTRADA] Chat próprio (${msg.to}): ${msg.body}`);
  const payload = JSON.stringify({
    from: msg.to,
    text: msg.body,
    timestamp: Date.now(),
  });
  mqttClient.publish('bot/entrada', payload);
});

mqttClient.on('message', async (topic, message) => {
  if (topic !== 'bot/saida') return;
  try {
    const data = JSON.parse(message.toString());
    if (!data.to || !data.text) return;

    if (!authorizedList.includes(data.to)) {
      console.log(`[BLOQUEADO] Destino não autorizado: ${data.to}`);
      return;
    }

    if (!canSendMessage()) {
      console.warn('[PROTEÇÃO] Limite de 8 msgs/min atingido. Envio bloqueado.');
      return;
    }

    const finalText = data.text.startsWith('⚠️') ? data.text : `🤖 ${data.text}`;
    const sentMsg = await client.sendMessage(data.to, finalText);
    botSentIds.add(sentMsg.id._serialized);
    console.log(`[SAÍDA] Enviado no seu chat próprio: ${finalText}`);
  } catch (err) {
    console.error('Erro ao processar mensagem de bot/saida:', err.message);
  }
});

process.on('SIGINT', async () => {
  console.log('\nEncerrando bot com segurança...');
  try {
    await client.destroy();
  } catch (_) {}
  mqttClient.end();
  process.exit(0);
});

client.initialize();