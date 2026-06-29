import base64
import os
import tempfile
from typing import Dict
from urllib.parse import urlparse

from starlette.responses import JSONResponse

import src.utils as utils
from fastapi import FastAPI, status, Form
from fastapi.exceptions import HTTPException
from fastapi.responses import FileResponse
from src.configs import logger, UPLOADED_FILES_LOCATION
import src.shared_models as shared_models

import ctypes
import random
import string

app = FastAPI(docs_url="/_docs",
              redoc_url="/_redoc",
              title="Box image generation",
              )

#################### VIDEO RELATED ########################

# Load the shared library (libbox.so)
box_script_dir = os.path.dirname(os.path.abspath(__file__))
box_lib_path = os.path.join(box_script_dir, 'libs/libbox.so')
box_cdll = ctypes.CDLL(box_lib_path)
# Get function handle for the render function
box_render_func = box_cdll.render_box
# Define argument and return types
box_render_func.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p]
box_render_func.restype = ctypes.c_int

###########################################################
#################### ART RELATED ##########################
# Load the shared library (libnnft.so)
nft_script_dir = os.path.dirname(os.path.abspath(__file__))
nft_lib_path = os.path.join(nft_script_dir, 'libs/libnft.so')
nft_demo_img = os.path.join(nft_script_dir, 'libs/_2.jpeg')
nft_cdll = ctypes.CDLL(nft_lib_path)
# Get function handle for the render function
nft_render_func = nft_cdll.render_nft
# Define argument and return types
nft_render_func.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_wchar_p]
nft_render_func.restype = ctypes.c_int
nft_script_root = os.path.join(nft_script_dir, 'libs')
nft_font_path = os.path.join(nft_script_dir, 'libs/roboto.ttf')


###########################################################


@app.post("/render-box",
          summary="Renders a box image",
          response_class=FileResponse
          )
async def read_file(box_name: str = Form(default="Box", description="Box template to be used"),
                    text: str = Form(default="BOXCHAOS", description="Text to be put on a side"),
                    text_color: str = Form(default="rgba(255,255,255,0.7)", description="Text color in CSS string"),
                    side_logo: str = Form(default=None, description="Url of the image to be put on a side"),
                    lid_logo: str = Form(default=None, description="Url of the image to be put on the lid")):
    f1 = tempfile.NamedTemporaryFile(delete=False, suffix=".png")
    f2 = tempfile.NamedTemporaryFile(delete=False, suffix=".html")
    image_file_name = f1.name
    html_file_name = f2.name
    f1.close()
    f2.close()

    if side_logo and not side_logo.startswith(("http:", "https:", "ftp:")):
        side_logo = f"file://{UPLOADED_FILES_LOCATION}/{side_logo}"

    if lid_logo and not lid_logo.startswith(("http:", "https:", "ftp:")):
        lid_logo = f"file://{UPLOADED_FILES_LOCATION}/{lid_logo}"

    template_file_name = f"resources/boxes/{box_name}.jinja.html"
    template_replacements = {
        "text": text,
        "text_color": text_color,
        "logo_on_side": side_logo,
        "logo_on_lid": lid_logo
    }
    utils.render_template_from_file(template_file_name, html_file_name, template_replacements)

    return_code = os.system(f"process_ss.sh {html_file_name} {image_file_name}")

    logger.info(f"Return code: {return_code}")

    if return_code == 0:
        return FileResponse(path=image_file_name)
    else:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR)


@app.post("/render-video")
def render_video(request_payload: shared_models.VideoRenderRequest):
    try:
        # Prepare input parameters for the shared library
        byte_string = box_script_dir.encode('utf-8')
        output_param = request_payload.output_param.encode('utf-8')
        input_param = request_payload.input_param.encode('utf-8')
        root_dir = ctypes.c_char_p(byte_string)
        # Call the render function from the shared library
        try:
            ret = box_render_func(root_dir, output_param, input_param)
            if ret != 0:
                raise ValueError(f"Render function failed with return code {ret}.")
        except Exception as libbox_error:
            # Catch and log errors from libbox.so specifically
            print(f"Error in libbox render function: {str(libbox_error)}")
            raise HTTPException(
                status_code=500,
                detail=f"Error in libbox render function: {str(libbox_error)}"
            )

        # Path to the output video file
        video_path = f"/tmp/{request_payload.user_id}.webm"
        if not os.path.exists(video_path):
            raise FileNotFoundError("Generated video file not found.")

        # Option 1: Send video as Base64 with proper prefix
        try:
            with open(video_path, "rb") as video_file:
                video_bytes = video_file.read()
                video_base64 = f"data:video/webm;base64,{base64.b64encode(video_bytes).decode('utf-8')}"
                return JSONResponse(
                    {
                        "detail": "Video generated successfully!",
                        "video_base64": video_base64,
                    },
                    status_code=status.HTTP_200_OK,
                )
        except Exception as file_error:
            print(f"Error reading the video file: {str(file_error)}")
            raise HTTPException(
                status_code=500,
                detail=f"Error reading the video file: {str(file_error)}"
            )

        # Clean up the video file after use
        # if os.path.exists(video_path):
        #     try:
        #         os.remove(video_path)
        #         # Force garbage collection in Python
        #         gc.collect()
        #         print("Video removed after serving its purpose and garbage cleaned.")
        #     except Exception as cleanup_error:
        #         print(f"Error cleaning up video file: {str(cleanup_error)}")
        #         # Don't raise an exception for cleanup errors, log them instead.
        # # Return the generated video in base64 format
        # return JSONResponse(
        #     {
        #         "detail": "Video generated successfully!",
        #         "video_base64": video_base64,
        #     },
        #     status_code=status.HTTP_200_OK,
        # )

    except HTTPException as http_exc:
        # Re-raise HTTP exceptions to propagate them correctly
        raise http_exc

    except Exception as e:
        # Catch all other unexpected exceptions
        print(f"Unexpected error occurred during video rendering: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Unexpected error occurred during video rendering: {str(e)}"
        )


@app.post("/render-art")
def render_art(request_payload: shared_models.ArtRenderRequest):
    try:
        temp_file_name = generate_file_name()
        param = build_param_string(request_payload, temp_file_name)
        file_ext = "mp4" if request_payload.video_output else "jpg"
        data_tag = "video/mp4" if request_payload.video_output else "image/jpg"
        try:
            ret = nft_render_func(nft_script_root, param.get("param"), param.get("layers"), param.get("watermark"))
            if ret != 0:
                raise ValueError(f"Render function failed with return code {ret}.")
        except Exception as libbox_error:
            # Catch and log errors from libbox.so specifically
            print(f"Error in libnft render function: {str(libbox_error)}")
            return param
            # raise HTTPException(status_code=500, detail=f"Error in libnft render function: {str(libbox_error)}")

        # Path to the output video file
        art_path = f"/tmp/{temp_file_name}.{file_ext}"
        if not os.path.exists(art_path):
            raise FileNotFoundError("Generated img file not found.")

        # Option 1: Send image as Base64 with proper prefix
        with open(art_path, "rb") as art_file:
            img_bytes = art_file.read()
            img_base64 = f"data:{data_tag};base64,{base64.b64encode(img_bytes).decode('utf-8')}"
            return JSONResponse(
                {
                    "detail": "Art generated successfully",
                    "base64": img_base64,
                    "parameters": param
                },
                status_code=status.HTTP_200_OK,
            )

    except Exception as error:
        print(f"Error reading the image file: {str(error)}")
        raise HTTPException(status_code=500, detail=f"Error reading the video file: {str(error)}")


def generate_file_name() -> str:
    """Generate a 12-character uppercase alphanumeric coupon code."""
    return ''.join(random.choices(string.ascii_uppercase + string.digits, k=12))


def get_file_extension(file_url: str):
    try:
        # Parse the URL and extract the file path
        parsed_url = urlparse(file_url)
        file_name = os.path.basename(parsed_url.path)

        # Extract the extension
        file_extension = os.path.splitext(file_name)[1]  # Includes the dot, e.g., ".png"

        if not file_extension:
            return "jpg"

        return file_extension

    except Exception as e:
        return "jpg"


def build_param_string(request_payload: shared_models.ArtRenderRequest, temp_file_name: str):
    # Generate multiple shape paths
    shape_params = ""
    counter = 1
    file_ext = "mp4" if request_payload.video_output else "jpg"
    if len(request_payload.kind) == 1 and request_payload.kind[0].lower() == 'none':
        shape_params += f""
    else:
        for kind_item in request_payload.kind:
            if kind_item == 'default':
                if request_payload.video_output:
                    # shape_params += " {{default: true} {motion:{}} {scan:2}}"
                    shape_params += f" {{{{default: true}} {{motion:{request_payload.video_motion}}} {{scan:{request_payload.video_scan}}}}}"
                else:
                    shape_params += " {{default: true}}" if counter == 1 else " {{default: true} {trans: 60}}"
            else:
                if kind_item != 'english':
                    shape_params += f" {{{{bright:{request_payload.bright}}} {{size:{calculate_size(counter, 100)}}} {{motion:{request_payload.video_motion}}} {{scan:{request_payload.video_scan}}}"
                    counter += 1
                    for item in range(1, get_kind_range(kind_item)):
                        shape_path = os.path.join(nft_script_dir, f'libs/{kind_item}/{item}.png')
                        shape_params += f" {{shape:{shape_path}}}"
                    shape_params += "}"
                else:
                    shape_params += f" {{{{passage: {request_payload.english_art}}} {{font:/app/src/libs/roboto.ttf}} {{embold:2000}} {{frt:1}} {{motion: {request_payload.video_motion}}} {{scan: {request_payload.video_scan}}}}}"

    # Build the full param string
    param = (
        f"{{input:{request_payload.image}}} "
        f"{{output:/tmp/{temp_file_name}.{file_ext}}}"
        f"{{filter:{request_payload.filter}}} "
        f"{{size:{request_payload.size},{request_payload.size}}} "
        f"{{bcolor:{request_payload.bcolor}}} "
        f"{{int:{request_payload.int}}} "
        f"{{t:{request_payload.t}}} "
        f"{{b:{request_payload.b}}} "
        f"{{gap:{request_payload.gap}}} "
        f"{{max:{request_payload.max}}} "
        f"{{min:{request_payload.min}}} "
        f"{{ero:{request_payload.ero}}} "
        f"{{algo:{request_payload.algo}}}"
    )

    if request_payload.video_output:
        param += f"{{start_angle:{request_payload.video_start_angle}}} {{end_angle:{request_payload.video_end_angle}}}"

    watermark = f'{{type:text}} {{text:BoxChaos Inc.}} {{font:/app/src/libs/roboto.ttf}} {{font_size:1}} {{fcolor:0,0,0,150}} {{pos:0,0}} {{size:0,0}}'

    return {"param": param, "layers": f"{shape_params}", "watermark": ""}


def get_kind_range(kind) -> int:
    if kind == 'alphabet':
        return 27
    elif kind == 'animals':
        return 11
    elif kind == 'emoji':
        return 13
    elif kind == 'flower':
        return 11
    elif kind == 'food':
        return 13
    elif kind == 'gear':
        return 14
    elif kind == 'geometry':
        return 22
    elif kind == 'math':
        return 9
    elif kind == 'number':
        return 11
    elif kind == 'skull':
        return 12
    else:
        return 1


def calculate_size(level: int, base_value: int):
    if not (1 <= level <= 10):
        level = 1
    if base_value < 100:
        base_value = 100
    # Logic for decreasing by 30% per level step (capped to minimum 10)
    percentage = max(100 - ((level - 1) * 30), 10)
    return int(max(base_value * percentage / 100, 10))


def calculate_brightness(level: int, base_value: int):
    if level == 1:
        return base_value
    elif level == 2:
        return base_value + 20
    elif level == 3:
        return base_value + 40
    else:
        return base_value
