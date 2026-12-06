import logging
from flask import Response, current_app, jsonify
import json
import requests
import re

TIME_OUT_TIME = 10

def log_http_response(response, function_name):
    logging.info(f"Response within function {function_name}")
    logging.info(f"Status: {response.status_code}")
    logging.info(f"Content-type: {response.headers.get('content-type')}")
    logging.info(f"Body: {response.text}")


def get_text_message_input(recipient, text):
    return json.dumps(
        {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": recipient,
            "type": "text",
            "text": {"preview_url": False, "body": text},
        }
    )


def generate_llm_response(user_name, phone_number, message_text):
    # Return text in uppercase
    return user_name + "said" + message_text.upper() + "from" + str(phone_number)


def send_message_back(data) -> Response:
    headers = {
        "Content-type": "application/json",
        "Authorization": f"Bearer {current_app.config['ACCESS_TOKEN']}",
    }

    url = f"https://graph.facebook.com/{current_app.config['VERSION']}/{current_app.config['PHONE_NUMBER_ID']}/messages"

    try:
        response = requests.post(
            url, data=data, headers=headers, timeout=TIME_OUT_TIME
        )
    except requests.Timeout:
        logging.error("Timeout occurred while sending message")
        return jsonify({"status": "error", "message": f"Request timed out, no response within {TIME_OUT_TIME} seconds"}), 408
    except (
        requests.RequestException
    ) as e:
        logging.error(f"Request failed due to: {e}")
        return jsonify({"status": "error", "message": "Failed to send message"}), 500
    else:
        log_http_response(response, "send_message_back")
        return response


def process_response_for_whatsapp(text):
    # Remove brackets
    pattern = r"\【.*?\】"
    # Substitute the pattern with an empty string
    text = re.sub(pattern, "", text).strip()

    # Pattern to find double asterisks including the word(s) in between
    pattern = r"\*\*(.*?)\*\*"

    # Replacement pattern with single asterisks
    replacement = r"*\1*"

    # Substitute occurrences of the pattern with the replacement
    whatsapp_style_text = re.sub(pattern, replacement, text)

    return whatsapp_style_text


def process_whatsapp_message(response):
    data = get_text_message_input(current_app.config["RECIPIENT_WAID"], response)
    send_message(data)

def is_status_update(body):
    return bool(body.get("entry", [{}])[0].get("changes", [{}])[0].get("value", {}).get("statuses"))

def is_valid_whatsapp_message(body):
    #  check wheter multiple messages or 1
    return bool(get_message_text(body))

def get_message_info(body):
    wa_id = body["entry"][0]["changes"][0]["value"]["contacts"][0]["wa_id"]
    user_name = body["entry"][0]["changes"][0]["value"]["contacts"][0]["profile"]["name"]
    phone_number = body["entry"][0]["changes"][0]["value"]["contacts"][0]["wa_number"] # ?????
    message_text = get_message_text(body)
    return {
        wa_id: wa_id,
        user_name: user_name,
        phone_number: phone_number,
        message_text: message_text
    }

def get_message_text(body):
    return body.get("entry", [{}])[0].get("changes", [{}])[0].get("value", {}).get("messages", [{}])[0].get("text", {}).get("body", {})