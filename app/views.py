import logging
import json
from sys import exception

from flask import Blueprint, request, jsonify, current_app

from .decorators.security import signature_required
from .utils.whatsapp_utils import (
    generate_llm_response,
    get_message_info,
    is_status_update,
    process_response_for_whatsapp,
    is_valid_whatsapp_message,
    send_message_back,
)
from .utils.twilio_utils import process_twilio_message

webhook_blueprint = Blueprint("webhook", __name__)


def handle_message():
    """
    Handle incoming webhook events from the WhatsApp API.

    This function processes incoming WhatsApp messages and other events,
    such as delivery statuses. If the event is a valid message, it gets
    processed. If the incoming payload is not a recognized WhatsApp event,
    an error is returned.

    Every message send will trigger 4 HTTP requests to your webhook: message, sent, delivered, read.

    Returns:
        response: A tuple containing a JSON response and an HTTP status code.
    """
    body = request.get_json()
    logging.info(f"request body: {body}")

    # Check if status update
    status_update = is_status_update(body)
    if (status_update):
        logging.info("Received a WhatsApp status update: ", status_update)
        return jsonify({"status": "ok"}), 200

    # Check if request is WhatsApp API event
    is_valid_message = is_valid_whatsapp_message(body)
    if not is_valid_message:
        logging.info("Received invalid whatsapp message: ", status_update)
        return (
                jsonify({"status": "error", "message": "Not a WhatsApp API event"}),
                404,
            )
    
    try:
        wa_id, user_name, phone_number, message_text = get_message_info(body)
        llm_response = generate_llm_response(user_name, phone_number, message_text)
        whatsapp_text = process_response_for_whatsapp(llm_response)
        send_message_back(whatsapp_text)
        return jsonify({"status": "ok"}), 200  # Meta only needs a quick acknowledgement of the webhook. 
    except Exception as e:
        logging.error("Error occured: ", e)
        return (
                jsonify({"status": "internal server error", "message": e}),
                300,
            )


# Required webhook verifictaion for WhatsApp
def verify():
    # Parse params from the webhook verification request
    mode = request.args.get("hub.mode")
    token = request.args.get("hub.verify_token")
    challenge = request.args.get("hub.challenge")
    # Check if a token and mode were sent
    if mode and token:
        # Check the mode and token sent are correct
        if mode == "subscribe" and token == current_app.config["VERIFY_TOKEN"]:
            # Respond with 200 OK and challenge token from the request
            logging.info("WEBHOOK_VERIFIED")
            return challenge, 200
        else:
            # Responds with '403 Forbidden' if verify tokens do not match
            logging.info("VERIFICATION_FAILED")
            return jsonify({"status": "error", "message": "Verification failed"}), 403
    else:
        # Responds with '400 Bad Request' if verify tokens do not match
        logging.info("MISSING_PARAMETER")
        return jsonify({"status": "error", "message": "Missing parameters"}), 400


@webhook_blueprint.route("/", methods=["GET"])
def index():
    logging.info("Received a health check request")
    return jsonify({
        "service": "WhatsApp2 Webhook API",
        "status": "running",
        "version": "1.0.0",
        "endpoints": {
            "webhook": "/webhook",
            "twilio_webhook": "/webhook/twilio",
            "health": "/",
        },
        "documentation": "https://developers.facebook.com/docs/whatsapp/cloud-api",
    }), 200


@webhook_blueprint.route("/webhook", methods=["GET"])
def webhook_get():
    logging.info("Received a WhatsApp verification request")
    return verify()

@webhook_blueprint.route("/webhook", methods=["POST"])
@signature_required
def webhook_post():
    logging.info("Received a WhatsApp message")
    return handle_message()


@webhook_blueprint.route("/webhook/twilio", methods=["POST"])
def twilio_webhook():
    form = request.form.to_dict()
    logging.info("Received a Twilio message: %s", form)
    incoming_body = form.get("Body", "")
    sender = form.get("From", "")
    return process_twilio_message(incoming_body, sender)


@webhook_blueprint.route("/webhook/twilio/status", methods=["POST"])
def twilio_status():
    form = request.form.to_dict()
    logging.info(
        "Received a Twilio status update: %s sid=%s from=%s to=%s",
        form.get("MessageStatus"),
        form.get("MessageSid"),
        form.get("From"),
        form.get("To"),
    )
    return jsonify({"status": "ok"}), 200